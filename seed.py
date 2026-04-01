"""
Script d'initialisation de la base de données.
Crée les tables et un compte super-admin par défaut.
Usage : python seed.py
"""
from werkzeug.security import generate_password_hash
from app import create_app, db
from app.models import User, Config


def seed():
    app = create_app()
    with app.app_context():
        db.create_all()

        # Config globale (singleton)
        Config.get()

        # Super-admin par défaut si aucun n'existe
        if not User.query.filter_by(role="super_admin").first():
            super_admin = User(
                email="admin@cave.fr",
                password_hash=generate_password_hash("changeme"),
                nom="Admin",
                prenom="Super",
                role="super_admin",
                statut="valide",
            )
            db.session.add(super_admin)
            db.session.commit()
            print("Super-admin créé : admin@cave.fr / changeme")
            print("IMPORTANT : changez le mot de passe immédiatement !")
        else:
            print("Un super-admin existe déjà.")

        print("Base de données initialisée.")


if __name__ == "__main__":
    seed()
