from datetime import datetime

from flask import render_template, redirect, url_for, flash, request, send_file
from flask_login import login_required

from .. import db
from ..models import Cepage, Config, Registration, Slot, User
from ..utils import (
    role_required,
    semaine_iso_courante,
    semaine_precedente,
    semaine_suivante,
    dates_de_la_semaine,
    slots_par_date,
    generer_export_excel,
)
from . import bp


# ---------------------------------------------------------------------------
# Dashboard
# ---------------------------------------------------------------------------

@bp.route("/")
@login_required
@role_required("admin", "super_admin")
def dashboard():
    nb_attente = User.query.filter_by(role="viticulteur", statut="en_attente").count()
    nb_viticulteurs = User.query.filter_by(role="viticulteur", statut="valide").count()
    annee_courante, semaine_courante = semaine_iso_courante()
    nb_slots = Slot.query.filter_by(annee=annee_courante, semaine_iso=semaine_courante).count()
    return render_template(
        "admin/dashboard.html",
        nb_attente=nb_attente,
        nb_viticulteurs=nb_viticulteurs,
        nb_slots=nb_slots,
        semaine_courante=semaine_courante,
        annee_courante=annee_courante,
    )


# ---------------------------------------------------------------------------
# Planning admin
# ---------------------------------------------------------------------------

@bp.route("/planning")
@login_required
@role_required("admin", "super_admin")
def planning():
    annee_courante, semaine_courante = semaine_iso_courante()
    try:
        semaine = int(request.args.get("semaine", semaine_courante))
        annee = int(request.args.get("annee", annee_courante))
    except ValueError:
        semaine, annee = semaine_courante, annee_courante

    dates = dates_de_la_semaine(annee, semaine)
    slots = slots_par_date(annee, semaine)
    sem_prec = semaine_precedente(annee, semaine)
    sem_suiv = semaine_suivante(annee, semaine)

    # Détail des inscriptions par slot pour la vue admin
    inscrits_par_slot = {}
    for slot_list in slots.values():
        for slot in slot_list:
            inscrits_par_slot[slot.id] = (
                Registration.query.filter_by(slot_id=slot.id)
                .join(User)
                .order_by(User.nom)
                .all()
            )

    return render_template(
        "admin/planning.html",
        semaine=semaine,
        annee=annee,
        dates=dates,
        slots=slots,
        inscrits_par_slot=inscrits_par_slot,
        sem_prec=sem_prec,
        sem_suiv=sem_suiv,
        annee_courante=annee_courante,
    )


# ---------------------------------------------------------------------------
# CRUD Créneaux
# ---------------------------------------------------------------------------

@bp.route("/slot/nouveau", methods=["GET", "POST"])
@login_required
@role_required("admin", "super_admin")
def slot_nouveau():
    cepages = Cepage.query.order_by(Cepage.nom).all()

    if request.method == "POST":
        slot, erreurs = _slot_depuis_form(request.form)
        if erreurs:
            for e in erreurs:
                flash(e, "danger")
            return render_template("admin/slot_form.html", cepages=cepages, slot=None)

        db.session.add(slot)
        db.session.commit()
        flash("Créneau créé.", "success")
        return redirect(url_for("admin.planning", semaine=slot.semaine_iso, annee=slot.annee))

    return render_template("admin/slot_form.html", cepages=cepages, slot=None)


@bp.route("/slot/<int:slot_id>/modifier", methods=["GET", "POST"])
@login_required
@role_required("admin", "super_admin")
def slot_modifier(slot_id):
    slot = Slot.query.get_or_404(slot_id)
    cepages = Cepage.query.order_by(Cepage.nom).all()

    if request.method == "POST":
        updated, erreurs = _slot_depuis_form(request.form, slot)
        if erreurs:
            for e in erreurs:
                flash(e, "danger")
            return render_template("admin/slot_form.html", cepages=cepages, slot=slot)

        db.session.commit()
        flash("Créneau mis à jour.", "success")
        return redirect(url_for("admin.planning", semaine=updated.semaine_iso, annee=updated.annee))

    return render_template("admin/slot_form.html", cepages=cepages, slot=slot)


@bp.route("/slot/<int:slot_id>/supprimer", methods=["POST"])
@login_required
@role_required("admin", "super_admin")
def slot_supprimer(slot_id):
    slot = Slot.query.get_or_404(slot_id)
    semaine, annee = slot.semaine_iso, slot.annee
    db.session.delete(slot)
    db.session.commit()
    flash("Créneau supprimé (ainsi que les inscriptions associées).", "warning")
    return redirect(url_for("admin.planning", semaine=semaine, annee=annee))


def _slot_depuis_form(form, slot=None):
    """Parse et valide le formulaire créneau. Retourne (slot, erreurs)."""
    erreurs = []
    try:
        d = datetime.strptime(form.get("date", ""), "%Y-%m-%d").date()
    except ValueError:
        erreurs.append("Date invalide.")
        d = None

    try:
        h_debut = datetime.strptime(form.get("heure_debut", ""), "%H:%M").time()
    except ValueError:
        erreurs.append("Heure de début invalide.")
        h_debut = None

    try:
        h_fin = datetime.strptime(form.get("heure_fin", ""), "%H:%M").time()
    except ValueError:
        erreurs.append("Heure de fin invalide.")
        h_fin = None

    try:
        quantite_max = float(form.get("quantite_max", 0))
        if quantite_max <= 0:
            raise ValueError
    except ValueError:
        erreurs.append("La quantité max doit être un nombre positif.")
        quantite_max = None

    if h_debut and h_fin and h_fin <= h_debut:
        erreurs.append("L'heure de fin doit être après l'heure de début.")

    cepage_id = form.get("cepage_id") or None
    if cepage_id:
        cepage_id = int(cepage_id)

    degre_attendu = form.get("degre_attendu", "").strip() or None
    commentaire = form.get("commentaire", "").strip() or None

    if erreurs:
        return slot, erreurs

    iso = d.isocalendar()

    if slot is None:
        slot = Slot(
            date=d,
            heure_debut=h_debut,
            heure_fin=h_fin,
            quantite_max=quantite_max,
            cepage_id=cepage_id,
            degre_attendu=degre_attendu,
            commentaire=commentaire,
            semaine_iso=iso.week,
            annee=iso.year,
        )
    else:
        slot.date = d
        slot.heure_debut = h_debut
        slot.heure_fin = h_fin
        slot.quantite_max = quantite_max
        slot.cepage_id = cepage_id
        slot.degre_attendu = degre_attendu
        slot.commentaire = commentaire
        slot.semaine_iso = iso.week
        slot.annee = iso.year

    return slot, []


# ---------------------------------------------------------------------------
# CRUD Cépages
# ---------------------------------------------------------------------------

@bp.route("/cepages")
@login_required
@role_required("admin", "super_admin")
def cepages():
    liste = Cepage.query.order_by(Cepage.nom).all()
    return render_template("admin/cepages.html", cepages=liste)


@bp.route("/cepages/ajouter", methods=["POST"])
@login_required
@role_required("admin", "super_admin")
def cepage_ajouter():
    nom = request.form.get("nom", "").strip()
    if not nom:
        flash("Le nom du cépage est obligatoire.", "danger")
        return redirect(url_for("admin.cepages"))
    if Cepage.query.filter_by(nom=nom).first():
        flash("Ce cépage existe déjà.", "warning")
        return redirect(url_for("admin.cepages"))
    db.session.add(Cepage(nom=nom))
    db.session.commit()
    flash(f"Cépage « {nom} » ajouté.", "success")
    return redirect(url_for("admin.cepages"))


@bp.route("/cepages/<int:cepage_id>/supprimer", methods=["POST"])
@login_required
@role_required("admin", "super_admin")
def cepage_supprimer(cepage_id):
    cepage = Cepage.query.get_or_404(cepage_id)
    if cepage.slots:
        flash("Impossible de supprimer ce cépage : il est utilisé par des créneaux.", "danger")
        return redirect(url_for("admin.cepages"))
    db.session.delete(cepage)
    db.session.commit()
    flash(f"Cépage « {cepage.nom} » supprimé.", "warning")
    return redirect(url_for("admin.cepages"))


# ---------------------------------------------------------------------------
# Gestion utilisateurs
# ---------------------------------------------------------------------------

@bp.route("/utilisateurs")
@login_required
@role_required("admin", "super_admin")
def utilisateurs():
    en_attente = User.query.filter_by(role="viticulteur", statut="en_attente").order_by(User.created_at).all()
    valides = User.query.filter_by(role="viticulteur", statut="valide").order_by(User.nom).all()
    refuses = User.query.filter_by(role="viticulteur", statut="refuse").order_by(User.nom).all()
    return render_template(
        "admin/utilisateurs.html",
        en_attente=en_attente,
        valides=valides,
        refuses=refuses,
    )


@bp.route("/utilisateurs/<int:user_id>/valider", methods=["POST"])
@login_required
@role_required("admin", "super_admin")
def valider_user(user_id):
    user = User.query.get_or_404(user_id)
    user.statut = "valide"
    db.session.commit()
    flash(f"{user.prenom} {user.nom} est maintenant validé.", "success")
    return redirect(url_for("admin.utilisateurs"))


@bp.route("/utilisateurs/<int:user_id>/refuser", methods=["POST"])
@login_required
@role_required("admin", "super_admin")
def refuser_user(user_id):
    user = User.query.get_or_404(user_id)
    user.statut = "refuse"
    db.session.commit()
    flash(f"{user.prenom} {user.nom} a été refusé.", "warning")
    return redirect(url_for("admin.utilisateurs"))


@bp.route("/utilisateurs/<int:user_id>/quota", methods=["GET", "POST"])
@login_required
@role_required("admin", "super_admin")
def quota_user(user_id):
    user = User.query.get_or_404(user_id)
    cfg = Config.get()

    if request.method == "POST":
        q_jour = request.form.get("quota_jour", "").strip()
        q_semaine = request.form.get("quota_semaine", "").strip()

        user.quota_jour_override = float(q_jour) if q_jour else None
        user.quota_semaine_override = float(q_semaine) if q_semaine else None
        db.session.commit()
        flash("Quotas mis à jour.", "success")
        return redirect(url_for("admin.utilisateurs"))

    return render_template("admin/quota_user.html", user=user, config=cfg)


# ---------------------------------------------------------------------------
# Quotas globaux
# ---------------------------------------------------------------------------

@bp.route("/quotas-globaux", methods=["GET", "POST"])
@login_required
@role_required("admin", "super_admin")
def quotas_globaux():
    cfg = Config.get()

    if request.method == "POST":
        try:
            cfg.quota_global_jour = float(request.form.get("quota_global_jour", 50))
            cfg.quota_global_semaine = float(request.form.get("quota_global_semaine", 200))
            db.session.commit()
            flash("Quotas globaux mis à jour.", "success")
        except ValueError:
            flash("Valeurs invalides.", "danger")
        return redirect(url_for("admin.quotas_globaux"))

    return render_template("admin/quotas_globaux.html", config=cfg)


# ---------------------------------------------------------------------------
# Export Excel
# ---------------------------------------------------------------------------

@bp.route("/export")
@login_required
@role_required("admin", "super_admin")
def export_excel():
    annee_courante, semaine_courante = semaine_iso_courante()
    try:
        semaine = int(request.args.get("semaine", semaine_courante))
        annee = int(request.args.get("annee", annee_courante))
    except ValueError:
        semaine, annee = semaine_courante, annee_courante

    buffer = generer_export_excel(annee, semaine)
    filename = f"apports_semaine{semaine}_{annee}.xlsx"
    return send_file(
        buffer,
        mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        as_attachment=True,
        download_name=filename,
    )
