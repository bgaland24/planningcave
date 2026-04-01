from flask import render_template, redirect, url_for, flash, request, abort
from flask_login import login_required, current_user

from .. import db
from ..models import Registration, Slot
from ..utils import (
    viticulteur_valide_required,
    semaine_iso_courante,
    semaine_precedente,
    semaine_suivante,
    dates_de_la_semaine,
    slots_par_date,
    enrichir_slot,
    verifier_quota,
)
from . import bp


@bp.route("/planning")
@login_required
@viticulteur_valide_required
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

    return render_template(
        "viti/planning.html",
        semaine=semaine,
        annee=annee,
        dates=dates,
        slots=slots,
        sem_prec=sem_prec,
        sem_suiv=sem_suiv,
        annee_courante=annee_courante,
    )


@bp.route("/inscrire/<int:slot_id>", methods=["GET", "POST"])
@login_required
@viticulteur_valide_required
def inscrire(slot_id):
    slot = Slot.query.get_or_404(slot_id)

    # Déjà inscrit ?
    existing = Registration.query.filter_by(user_id=current_user.id, slot_id=slot_id).first()
    if existing:
        flash("Vous êtes déjà inscrit sur ce créneau. Utilisez la modification.", "warning")
        return redirect(url_for("viti.planning", semaine=slot.semaine_iso, annee=slot.annee))

    enrichir_slot(slot)

    if request.method == "POST":
        try:
            quantite = float(request.form.get("quantite", 0))
        except ValueError:
            flash("Quantité invalide.", "danger")
            return render_template("viti/inscription_form.html", slot=slot, action="inscrire")

        if quantite <= 0:
            flash("La quantité doit être supérieure à 0.", "danger")
            return render_template("viti/inscription_form.html", slot=slot, action="inscrire")

        erreurs = verifier_quota(current_user, slot, quantite)
        if erreurs:
            for e in erreurs:
                flash(e, "danger")
            return render_template("viti/inscription_form.html", slot=slot, action="inscrire")

        reg = Registration(user_id=current_user.id, slot_id=slot.id, quantite=quantite)
        db.session.add(reg)
        db.session.commit()
        flash(f"Inscription confirmée : {quantite:.1f} t sur le créneau du {slot.date.strftime('%d/%m/%Y')}.", "success")
        return redirect(url_for("viti.planning", semaine=slot.semaine_iso, annee=slot.annee))

    return render_template("viti/inscription_form.html", slot=slot, action="inscrire")


@bp.route("/modifier/<int:registration_id>", methods=["GET", "POST"])
@login_required
@viticulteur_valide_required
def modifier(registration_id):
    reg = Registration.query.get_or_404(registration_id)
    if reg.user_id != current_user.id:
        abort(403)

    slot = reg.slot
    enrichir_slot(slot, registration=reg)

    if request.method == "POST":
        try:
            quantite = float(request.form.get("quantite", 0))
        except ValueError:
            flash("Quantité invalide.", "danger")
            return render_template("viti/inscription_form.html", slot=slot, action="modifier", registration=reg)

        if quantite <= 0:
            flash("La quantité doit être supérieure à 0.", "danger")
            return render_template("viti/inscription_form.html", slot=slot, action="modifier", registration=reg)

        erreurs = verifier_quota(current_user, slot, quantite, exclude_registration_id=reg.id)
        if erreurs:
            for e in erreurs:
                flash(e, "danger")
            return render_template("viti/inscription_form.html", slot=slot, action="modifier", registration=reg)

        reg.quantite = quantite
        db.session.commit()
        flash(f"Inscription modifiée : {quantite:.1f} t.", "success")
        return redirect(url_for("viti.planning", semaine=slot.semaine_iso, annee=slot.annee))

    return render_template("viti/inscription_form.html", slot=slot, action="modifier", registration=reg)


@bp.route("/annuler/<int:registration_id>", methods=["POST"])
@login_required
@viticulteur_valide_required
def annuler(registration_id):
    reg = Registration.query.get_or_404(registration_id)
    if reg.user_id != current_user.id:
        abort(403)

    slot = reg.slot
    db.session.delete(reg)
    db.session.commit()
    flash("Votre inscription a été annulée.", "info")
    return redirect(url_for("viti.planning", semaine=slot.semaine_iso, annee=slot.annee))


@bp.route("/mes-inscriptions")
@login_required
@viticulteur_valide_required
def mes_inscriptions():
    registrations = (
        Registration.query
        .filter_by(user_id=current_user.id)
        .join(Slot)
        .order_by(Slot.date.desc(), Slot.heure_debut.desc())
        .all()
    )
    return render_template("viti/mes_inscriptions.html", registrations=registrations)
