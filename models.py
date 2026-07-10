from flask_sqlalchemy import SQLAlchemy
from flask_login import UserMixin
from datetime import datetime

db = SQLAlchemy()

class User(UserMixin, db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False)
    password_hash = db.Column(db.String(128), nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=False)
    is_admin = db.Column(db.Boolean, default=False)
    is_active = db.Column(db.Boolean, default=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    smtp_configs = db.relationship('SmtpConfig', backref='user', lazy=True)
    mail_logs = db.relationship('MailLog', backref='user', lazy=True)

class SmtpConfig(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    name = db.Column(db.String(80), nullable=False)
    mail_server = db.Column(db.String(120), nullable=False)
    mail_port = db.Column(db.Integer, nullable=False, default=465)
    mail_use_ssl = db.Column(db.Boolean, default=True)
    mail_use_tls = db.Column(db.Boolean, default=False)
    username = db.Column(db.String(120), nullable=False)
    password = db.Column(db.String(128), nullable=False)
    sender_name = db.Column(db.String(80))
    is_default = db.Column(db.Boolean, default=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

class MailLog(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    smtp_config_id = db.Column(db.Integer, db.ForeignKey('smtp_config.id'))
    recipients = db.Column(db.Text, nullable=False)
    subject = db.Column(db.String(200), nullable=False)
    body = db.Column(db.Text)
    is_html = db.Column(db.Boolean, default=False)
    status = db.Column(db.String(20), default='pending')  # pending/sent/failed
    error_msg = db.Column(db.Text)
    sent_at = db.Column(db.DateTime, default=datetime.utcnow)

class SystemSetting(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    key = db.Column(db.String(80), unique=True, nullable=False)
    value = db.Column(db.String(200))
    
    @staticmethod
    def get(key, default=None):
        s = SystemSetting.query.filter_by(key=key).first()
        return s.value if s else default
    
    @staticmethod
    def set(key, value):
        s = SystemSetting.query.filter_by(key=key).first()
        if s:
            s.value = value
        else:
            s = SystemSetting(key=key, value=value)
            db.session.add(s)
