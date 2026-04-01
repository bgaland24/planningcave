from flask import render_template, redirect, url_for, request

from ..utils import (
    semaine_iso_courante,
    semaine_precedente,
    semaine_suivante,
    dates_de_la_semaine,
    slots_par_date,
)
from . import bp


@bp.route("/")
def index():
    annee, semaine = semaine_iso_courante()
    return redirect(url_for("public.planning", semaine=semaine, annee=annee))


@bp.route("/planning")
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
        "public/planning.html",
        semaine=semaine,
        annee=annee,
        dates=dates,
        slots=slots,
        sem_prec=sem_prec,
        sem_suiv=sem_suiv,
        annee_courante=annee_courante,
    )
