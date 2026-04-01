from datetime import datetime, timezone
from flask_login import UserMixin
from . import db


class User(UserMixin, db.Model):
    __tablename__ = "user"

    id = db.Column(db.Integer, primary_key=True)
    email = db.Column(db.String(150), unique=True, nullable=False)
    password_hash = db.Column(db.String(256), nullable=False)
    nom = db.Column(db.String(100), nullable=False)
    prenom = db.Column(db.String(100), nullable=False)
    telephone = db.Column(db.String(20))
    # super_admin | admin | oenologue | viticulteur
    role = db.Column(db.String(20), nullable=False, default="viticulteur")
    # en_attente | valide | refuse
    statut = db.Column(db.String(20), nullable=False, default="valide")
    quota_jour_override = db.Column(db.Float, nullable=True)
    quota_semaine_override = db.Column(db.Float, nullable=True)
    created_at = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc))

    registrations = db.relationship("Registration", backref="user", lazy=True, cascade="all, delete-orphan")

    def __repr__(self):
        return f"<User {self.email} [{self.role}]>"


class Config(db.Model):
    __tablename__ = "config"

    id = db.Column(db.Integer, primary_key=True)
    quota_global_jour = db.Column(db.Float, nullable=False, default=50.0)
    quota_global_semaine = db.Column(db.Float, nullable=False, default=200.0)

    @staticmethod
    def get():
        cfg = Config.query.get(1)
        if cfg is None:
            cfg = Config(id=1)
            db.session.add(cfg)
            db.session.commit()
        return cfg


class Cepage(db.Model):
    __tablename__ = "cepage"

    id = db.Column(db.Integer, primary_key=True)
    nom = db.Column(db.String(100), unique=True, nullable=False)

    slots = db.relationship("Slot", backref="cepage", lazy=True)

    def __repr__(self):
        return f"<Cepage {self.nom}>"


class Slot(db.Model):
    __tablename__ = "slot"
    __table_args__ = (
        db.Index("ix_slot_annee_semaine", "annee", "semaine_iso"),
    )

    id = db.Column(db.Integer, primary_key=True)
    date = db.Column(db.Date, nullable=False)
    heure_debut = db.Column(db.Time, nullable=False)
    heure_fin = db.Column(db.Time, nullable=False)
    quantite_max = db.Column(db.Float, nullable=False)
    cepage_id = db.Column(db.Integer, db.ForeignKey("cepage.id"), nullable=True)
    degre_attendu = db.Column(db.String(100), nullable=True)
    commentaire = db.Column(db.Text, nullable=True)
    semaine_iso = db.Column(db.Integer, nullable=False)
    annee = db.Column(db.Integer, nullable=False)

    registrations = db.relationship("Registration", backref="slot", lazy=True, cascade="all, delete-orphan")

    def __repr__(self):
        return f"<Slot {self.date} {self.heure_debut}-{self.heure_fin}>"


class Registration(db.Model):
    __tablename__ = "registration"
    __table_args__ = (
        db.UniqueConstraint("user_id", "slot_id", name="uq_user_slot"),
    )

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    slot_id = db.Column(db.Integer, db.ForeignKey("slot.id"), nullable=False)
    quantite = db.Column(db.Float, nullable=False)
    date_inscription = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc))

    def __repr__(self):
        return f"<Registration user={self.user_id} slot={self.slot_id} {self.quantite}t>"
