"""
Logique fonctionnelle : quotas, autorisations, semaines ISO, export Excel.
Aucune référence à Flask request/session ici — fonctions pures ou avec db uniquement.
"""
import io
from datetime import date, timedelta
from functools import wraps

from flask import abort
from flask_login import current_user
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment
from openpyxl.utils import get_column_letter

from . import db
from .models import Config, Registration, Slot


# ---------------------------------------------------------------------------
# Contrôle d'accès
# ---------------------------------------------------------------------------

def role_required(*roles):
    """Décorateur : restreint l'accès aux rôles listés."""
    def decorator(f):
        @wraps(f)
        def decorated(*args, **kwargs):
            if not current_user.is_authenticated:
                abort(401)
            if current_user.role not in roles:
                abort(403)
            return f(*args, **kwargs)
        return decorated
    return decorator


def viticulteur_valide_required(f):
    """Décorateur : viticulteur dont le statut est 'valide' uniquement."""
    @wraps(f)
    def decorated(*args, **kwargs):
        if not current_user.is_authenticated:
            abort(401)
        if current_user.role != "viticulteur":
            abort(403)
        if current_user.statut != "valide":
            abort(403)
        return f(*args, **kwargs)
    return decorated


# ---------------------------------------------------------------------------
# Semaines ISO
# ---------------------------------------------------------------------------

def semaine_iso_courante():
    """Retourne (annee_iso, semaine_iso) de la date du jour."""
    iso = date.today().isocalendar()
    return iso.year, iso.week


def dates_de_la_semaine(annee_iso: int, semaine_iso: int):
    """Retourne la liste des 7 dates (lundi → dimanche) pour une semaine ISO."""
    # Trouver le lundi de la semaine ISO
    jan4 = date(annee_iso, 1, 4)
    lundi = jan4 + timedelta(weeks=semaine_iso - 1, days=-jan4.weekday())
    return [lundi + timedelta(days=i) for i in range(7)]


def semaine_precedente(annee_iso: int, semaine_iso: int):
    """Retourne (annee, semaine) de la semaine précédente."""
    lundi = dates_de_la_semaine(annee_iso, semaine_iso)[0]
    iso = (lundi - timedelta(weeks=1)).isocalendar()
    return iso.year, iso.week


def semaine_suivante(annee_iso: int, semaine_iso: int):
    """Retourne (annee, semaine) de la semaine suivante."""
    lundi = dates_de_la_semaine(annee_iso, semaine_iso)[0]
    iso = (lundi + timedelta(weeks=1)).isocalendar()
    return iso.year, iso.week


# ---------------------------------------------------------------------------
# Quotas
# ---------------------------------------------------------------------------

def quota_effectif(user):
    """Retourne (quota_jour, quota_semaine) effectifs pour un viticulteur."""
    cfg = Config.get()
    q_jour = user.quota_jour_override if user.quota_jour_override is not None else cfg.quota_global_jour
    q_semaine = user.quota_semaine_override if user.quota_semaine_override is not None else cfg.quota_global_semaine
    return q_jour, q_semaine


def quantite_inscrite_jour(user_id: int, jour: date, exclude_registration_id: int = None) -> float:
    """Somme des tonnes inscrites par un viticulteur pour un jour donné."""
    q = (
        db.session.query(db.func.coalesce(db.func.sum(Registration.quantite), 0.0))
        .join(Slot)
        .filter(Registration.user_id == user_id, Slot.date == jour)
    )
    if exclude_registration_id:
        q = q.filter(Registration.id != exclude_registration_id)
    return q.scalar()


def quantite_inscrite_semaine(user_id: int, annee: int, semaine: int, exclude_registration_id: int = None) -> float:
    """Somme des tonnes inscrites par un viticulteur pour une semaine ISO."""
    q = (
        db.session.query(db.func.coalesce(db.func.sum(Registration.quantite), 0.0))
        .join(Slot)
        .filter(
            Registration.user_id == user_id,
            Slot.annee == annee,
            Slot.semaine_iso == semaine,
        )
    )
    if exclude_registration_id:
        q = q.filter(Registration.id != exclude_registration_id)
    return q.scalar()


def quantite_inscrite_creneau(slot_id: int, exclude_registration_id: int = None) -> float:
    """Somme des tonnes inscrites sur un créneau donné."""
    q = db.session.query(
        db.func.coalesce(db.func.sum(Registration.quantite), 0.0)
    ).filter(Registration.slot_id == slot_id)
    if exclude_registration_id:
        q = q.filter(Registration.id != exclude_registration_id)
    return q.scalar()


def verifier_quota(user, slot: Slot, quantite: float, exclude_registration_id: int = None) -> list[str]:
    """
    Vérifie toutes les contraintes de quota et de capacité créneau.
    Retourne une liste d'erreurs (vide = OK).
    """
    erreurs = []
    q_jour, q_semaine = quota_effectif(user)

    deja_jour = quantite_inscrite_jour(user.id, slot.date, exclude_registration_id)
    deja_semaine = quantite_inscrite_semaine(user.id, slot.annee, slot.semaine_iso, exclude_registration_id)
    deja_creneau = quantite_inscrite_creneau(slot.id, exclude_registration_id)

    if deja_jour + quantite > q_jour:
        reste = q_jour - deja_jour
        erreurs.append(
            f"Quota journalier dépassé : il vous reste {reste:.1f} t pour ce jour "
            f"(quota : {q_jour:.1f} t/jour)."
        )
    if deja_semaine + quantite > q_semaine:
        reste = q_semaine - deja_semaine
        erreurs.append(
            f"Quota hebdomadaire dépassé : il vous reste {reste:.1f} t pour cette semaine "
            f"(quota : {q_semaine:.1f} t/semaine)."
        )
    capacite_restante = slot.quantite_max - deja_creneau
    if quantite > capacite_restante:
        erreurs.append(
            f"Capacité du créneau insuffisante : {capacite_restante:.1f} t disponibles "
            f"sur {slot.quantite_max:.1f} t."
        )
    return erreurs


# ---------------------------------------------------------------------------
# Données planning pour les templates
# ---------------------------------------------------------------------------

def enrichir_slot(slot, registration=None):
    """Ajoute slot.inscrit et slot.pct sur un slot isolé (hors slots_par_date)."""
    inscrit = quantite_inscrite_creneau(slot.id, exclude_registration_id=registration.id if registration else None)
    slot.inscrit = inscrit
    slot.pct = round(inscrit / slot.quantite_max * 100, 1) if slot.quantite_max else 0
    slot.ma_registration = registration
    return slot


def slots_par_date(annee: int, semaine: int) -> dict:
    """
    Retourne un dict {date: [slot, ...]} pour une semaine ISO donnée,
    avec pour chaque slot les attributs supplémentaires :
      - slot.inscrit (tonnes déjà inscrites)
      - slot.pct (pourcentage de remplissage)
      - slot.ma_registration (Registration ou None, si user connecté viticulteur)
    """
    from flask_login import current_user

    slots = (
        Slot.query
        .filter_by(annee=annee, semaine_iso=semaine)
        .order_by(Slot.date, Slot.heure_debut)
        .all()
    )

    result = {}
    for slot in slots:
        inscrit = quantite_inscrite_creneau(slot.id)
        slot.inscrit = inscrit
        slot.pct = round(inscrit / slot.quantite_max * 100, 1) if slot.quantite_max else 0

        # Inscription de l'utilisateur courant (si viticulteur connecté)
        slot.ma_registration = None
        if (
            current_user.is_authenticated
            and current_user.role == "viticulteur"
            and current_user.statut == "valide"
        ):
            slot.ma_registration = Registration.query.filter_by(
                user_id=current_user.id, slot_id=slot.id
            ).first()

        result.setdefault(slot.date, []).append(slot)

    return result


# ---------------------------------------------------------------------------
# Export Excel
# ---------------------------------------------------------------------------

def generer_export_excel(annee: int, semaine: int) -> io.BytesIO:
    """Génère un fichier Excel du planning + inscriptions pour une semaine."""
    wb = Workbook()
    ws = wb.active
    ws.title = f"Semaine {semaine} - {annee}"

    # En-têtes
    headers = [
        "Date", "Heure début", "Heure fin", "Cépage", "Degré attendu",
        "Commentaire", "Quantité max (t)", "Viticulteur", "Prénom", "Téléphone",
        "Quantité inscrite (t)",
    ]
    header_fill = PatternFill("solid", fgColor="1F4E79")
    header_font = Font(color="FFFFFF", bold=True)

    for col, header in enumerate(headers, start=1):
        cell = ws.cell(row=1, column=col, value=header)
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = Alignment(horizontal="center")

    # Données
    slots = (
        Slot.query
        .filter_by(annee=annee, semaine_iso=semaine)
        .order_by(Slot.date, Slot.heure_debut)
        .all()
    )

    row = 2
    for slot in slots:
        cepage_nom = slot.cepage.nom if slot.cepage else ""
        regs = Registration.query.filter_by(slot_id=slot.id).all()

        if regs:
            for reg in regs:
                ws.append([
                    slot.date.strftime("%d/%m/%Y"),
                    slot.heure_debut.strftime("%H:%M"),
                    slot.heure_fin.strftime("%H:%M"),
                    cepage_nom,
                    slot.degre_attendu or "",
                    slot.commentaire or "",
                    slot.quantite_max,
                    reg.user.nom,
                    reg.user.prenom,
                    reg.user.telephone or "",
                    reg.quantite,
                ])
                row += 1
        else:
            # Créneau sans inscription
            ws.append([
                slot.date.strftime("%d/%m/%Y"),
                slot.heure_debut.strftime("%H:%M"),
                slot.heure_fin.strftime("%H:%M"),
                cepage_nom,
                slot.degre_attendu or "",
                slot.commentaire or "",
                slot.quantite_max,
                "", "", "", 0,
            ])
            row += 1

    # Largeurs de colonnes
    col_widths = [12, 12, 12, 20, 18, 30, 18, 20, 15, 15, 20]
    for i, width in enumerate(col_widths, start=1):
        ws.column_dimensions[get_column_letter(i)].width = width

    buffer = io.BytesIO()
    wb.save(buffer)
    buffer.seek(0)
    return buffer
