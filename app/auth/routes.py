from flask import render_template, redirect, url_for, flash, request
from flask_login import login_user, logout_user, login_required, current_user
from werkzeug.security import generate_password_hash, check_password_hash

from .. import db
from ..models import User
from . import bp


@bp.route("/login", methods=["GET", "POST"])
def login():
    if current_user.is_authenticated:
        return redirect(url_for("public.planning"))

    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        mdp = request.form.get("password", "")

        user = User.query.filter_by(email=email).first()
        if user is None or not check_password_hash(user.password_hash, mdp):
            flash("Email ou mot de passe incorrect.", "danger")
            return render_template("auth/login.html")

        login_user(user)

        if user.role == "viticulteur" and user.statut != "valide":
            return redirect(url_for("auth.attente"))

        next_page = request.args.get("next")
        if next_page:
            return redirect(next_page)

        if user.role in ("super_admin", "admin"):
            return redirect(url_for("admin.dashboard"))
        return redirect(url_for("public.planning"))

    return render_template("auth/login.html")


@bp.route("/logout", methods=["GET", "POST"])
@login_required
def logout():
    logout_user()
    flash("Vous êtes déconnecté.", "info")
    return redirect(url_for("auth.login"))


@bp.route("/register", methods=["GET", "POST"])
def register():
    if current_user.is_authenticated:
        return redirect(url_for("public.planning"))

    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        mdp = request.form.get("password", "")
        mdp_confirm = request.form.get("password_confirm", "")
        nom = request.form.get("nom", "").strip()
        prenom = request.form.get("prenom", "").strip()
        telephone = request.form.get("telephone", "").strip()

        erreurs = []
        if not email:
            erreurs.append("L'email est obligatoire.")
        if not nom:
            erreurs.append("Le nom est obligatoire.")
        if not prenom:
            erreurs.append("Le prénom est obligatoire.")
        if len(mdp) < 8:
            erreurs.append("Le mot de passe doit contenir au moins 8 caractères.")
        if mdp != mdp_confirm:
            erreurs.append("Les mots de passe ne correspondent pas.")
        if User.query.filter_by(email=email).first():
            erreurs.append("Cet email est déjà utilisé.")

        if erreurs:
            for e in erreurs:
                flash(e, "danger")
            return render_template("auth/register.html")

        user = User(
            email=email,
            password_hash=generate_password_hash(mdp),
            nom=nom,
            prenom=prenom,
            telephone=telephone,
            role="viticulteur",
            statut="en_attente",
        )
        db.session.add(user)
        db.session.commit()
        flash("Inscription réussie ! Votre compte est en attente de validation par la cave.", "success")
        return redirect(url_for("auth.login"))

    return render_template("auth/register.html")


@bp.route("/attente")
@login_required
def attente():
    if current_user.role != "viticulteur" or current_user.statut == "valide":
        return redirect(url_for("public.planning"))
    return render_template("auth/attente.html")
