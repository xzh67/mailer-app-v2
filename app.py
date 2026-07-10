import os
import io
from flask import Flask, render_template, request, redirect, url_for, flash, jsonify, abort
from flask_login import LoginManager, login_user, logout_user, login_required, current_user
from flask_mail import Mail, Message
from werkzeug.utils import secure_filename
import bcrypt
from datetime import datetime
from config import Config
from models import db, User, SmtpConfig, MailLog, SystemSetting

app = Flask(__name__)
app.config.from_object(Config)

db.init_app(app)
login_manager = LoginManager()
login_manager.init_app(app)
login_manager.login_view = 'login'
login_manager.login_message = '请先登录'

mail = Mail(app)

@login_manager.user_loader
def load_user(user_id):
    return User.query.get(int(user_id))

# ========== 辅助函数 ==========

def hash_password(password):
    return bcrypt.hashpw(password.encode('utf-8'), bcrypt.gensalt()).decode('utf-8')

def check_password(password, password_hash):
    return bcrypt.checkpw(password.encode('utf-8'), password_hash.encode('utf-8'))

def get_mail_config(smtp_config):
    """动态配置Flask-Mail"""
    app.config['MAIL_SERVER'] = smtp_config.mail_server
    app.config['MAIL_PORT'] = smtp_config.mail_port
    app.config['MAIL_USE_TLS'] = smtp_config.mail_use_tls
    app.config['MAIL_USE_SSL'] = smtp_config.mail_use_ssl
    app.config['MAIL_USERNAME'] = smtp_config.username
    app.config['MAIL_PASSWORD'] = smtp_config.password
    return Mail(app)

def admin_required(f):
    from functools import wraps
    @wraps(f)
    @login_required
    def decorated(*args, **kwargs):
        if not current_user.is_admin:
            abort(403)
        return f(*args, **kwargs)
    return decorated

# ========== 路由 ==========

@app.errorhandler(404)
def not_found(e):
    return render_template('404.html'), 404

@app.errorhandler(500)
def server_error(e):
    return render_template('500.html'), 500

@app.errorhandler(403)
def forbidden(e):
    return render_template('404.html', msg='权限不足'), 403

@app.route('/')
def index():
    if current_user.is_authenticated:
        return redirect(url_for('dashboard'))
    return redirect(url_for('login'))

# ----- 认证 -----

@app.route('/login', methods=['GET', 'POST'])
def login():
    if current_user.is_authenticated:
        return redirect(url_for('dashboard'))
    if request.method == 'POST':
        username = request.form.get('username', '').strip()
        password = request.form.get('password', '')
        user = User.query.filter_by(username=username).first()
        if user and check_password(password, user.password_hash):
            if not user.is_active:
                flash('账号已被禁用，请联系管理员', 'danger')
                return render_template('login.html')
            login_user(user)
            return redirect(url_for('dashboard'))
        flash('用户名或密码错误', 'danger')
    return render_template('login.html')

@app.route('/register', methods=['GET', 'POST'])
def register():
    # 检查注册是否开放
    if SystemSetting.get('registration_open', 'true') != 'true':
        flash('注册已关闭，请联系管理员', 'warning')
        return redirect(url_for('login'))
    if request.method == 'POST':
        username = request.form.get('username', '').strip()
        email = request.form.get('email', '').strip()
        password = request.form.get('password', '')
        admin_code = request.form.get('admin_code', '').strip()
        
        if len(username) < 2 or len(username) > 20:
            flash('用户名长度2-20个字符', 'danger')
            return render_template('register.html')
        if len(password) < 6:
            flash('密码至少6个字符', 'danger')
            return render_template('register.html')
        if User.query.filter_by(username=username).first():
            flash('用户名已存在', 'danger')
            return render_template('register.html')
        if User.query.filter_by(email=email).first():
            flash('邮箱已被注册', 'danger')
            return render_template('register.html')
        
        is_admin = False
        if admin_code:
            if admin_code == app.config['ADMIN_CODE']:
                is_admin = True
            else:
                flash('管理员邀请码错误', 'danger')
                return render_template('register.html')
        
        # 第一个用户自动成为管理员
        if User.query.count() == 0:
            is_admin = True
        
        user = User(username=username, email=email, password_hash=hash_password(password), is_admin=is_admin)
        db.session.add(user)
        db.session.commit()
        flash('注册成功，请登录', 'success')
        return redirect(url_for('login'))
    return render_template('register.html')

@app.route('/logout')
@login_required
def logout():
    logout_user()
    return redirect(url_for('login'))

# ----- 用户面板 -----

@app.route('/dashboard')
@login_required
def dashboard():
    stats = {
        'total_sent': MailLog.query.filter_by(user_id=current_user.id).count(),
        'success': MailLog.query.filter_by(user_id=current_user.id, status='sent').count(),
        'failed': MailLog.query.filter_by(user_id=current_user.id, status='failed').count(),
        'smtp_configs': SmtpConfig.query.filter_by(user_id=current_user.id).count(),
    }
    recent_logs = MailLog.query.filter_by(user_id=current_user.id).order_by(MailLog.sent_at.desc()).limit(5).all()
    return render_template('dashboard.html', stats=stats, recent_logs=recent_logs)

# ----- SMTP配置 -----

@app.route('/smtp', methods=['GET', 'POST'])
@login_required
def smtp_config():
    if request.method == 'POST':
        name = request.form.get('name', '').strip()
        mail_server = request.form.get('mail_server', '').strip()
        mail_port = int(request.form.get('mail_port', 465))
        mail_use_ssl = request.form.get('mail_use_ssl') == 'on'
        mail_use_tls = request.form.get('mail_use_tls') == 'on'
        username = request.form.get('username', '').strip()
        password = request.form.get('password', '')
        sender_name = request.form.get('sender_name', '').strip()
        is_default = request.form.get('is_default') == 'on'
        
        if not all([name, mail_server, username, password]):
            flash('请填写必填字段', 'danger')
            return render_template('smtp_config.html', configs=SmtpConfig.query.filter_by(user_id=current_user.id).all())
        
        if is_default:
            SmtpConfig.query.filter_by(user_id=current_user.id).update({'is_default': False})
        
        config = SmtpConfig(
            user_id=current_user.id, name=name, mail_server=mail_server,
            mail_port=mail_port, mail_use_ssl=mail_use_ssl, mail_use_tls=mail_use_tls,
            username=username, password=password, sender_name=sender_name, is_default=is_default
        )
        db.session.add(config)
        db.session.commit()
        flash('SMTP配置添加成功', 'success')
        return redirect(url_for('smtp_config'))
    
    configs = SmtpConfig.query.filter_by(user_id=current_user.id).all()
    return render_template('smtp_config.html', configs=configs)

@app.route('/smtp/<int:cid>/delete', methods=['POST'])
@login_required
def smtp_delete(cid):
    config = SmtpConfig.query.get_or_404(cid)
    if config.user_id != current_user.id:
        abort(403)
    db.session.delete(config)
    db.session.commit()
    flash('配置已删除', 'success')
    return redirect(url_for('smtp_config'))

@app.route('/smtp/<int:cid>/default', methods=['POST'])
@login_required
def smtp_default(cid):
    config = SmtpConfig.query.get_or_404(cid)
    if config.user_id != current_user.id:
        abort(403)
    SmtpConfig.query.filter_by(user_id=current_user.id).update({'is_default': False})
    config.is_default = True
    db.session.commit()
    flash('已设为默认', 'success')
    return redirect(url_for('smtp_config'))

@app.route('/smtp/<int:cid>/test', methods=['POST'])
@login_required
def smtp_test(cid):
    config = SmtpConfig.query.get_or_404(cid)
    if config.user_id != current_user.id:
        abort(403)
    test_to = request.form.get('test_to', '').strip()
    if not test_to:
        return jsonify({'success': False, 'msg': '请输入测试收件人'}), 400
    try:
        m = get_mail_config(config)
        sender = config.username
        if config.sender_name:
            sender = f"{config.sender_name} <{config.username}>"
        msg = Message('SMTP测试邮件', sender=sender, recipients=[test_to])
        msg.body = f'这是一封来自Mailer系统的测试邮件。\n\nSMTP配置：{config.name}\n服务器：{config.mail_server}:{config.mail_port}\n发送时间：{datetime.now().strftime("%Y-%m-%d %H:%M:%S")}'
        m.send(msg)
        return jsonify({'success': True, 'msg': '测试邮件发送成功'})
    except Exception as e:
        return jsonify({'success': False, 'msg': str(e)}), 500

# ----- 发送邮件 -----

@app.route('/send', methods=['GET', 'POST'])
@login_required
def send_mail():
    configs = SmtpConfig.query.filter_by(user_id=current_user.id).all()
    if not configs:
        flash('请先配置SMTP', 'warning')
        return redirect(url_for('smtp_config'))
    if request.method == 'POST':
        smtp_id = int(request.form.get('smtp_config', 0))
        recipients = request.form.get('recipients', '').strip()
        subject = request.form.get('subject', '').strip()
        body = request.form.get('body', '')
        is_html = request.form.get('is_html') == 'on'
        
        if not all([smtp_id, recipients, subject]):
            flash('请填写必填字段', 'danger')
            return render_template('send_mail.html', configs=configs)
        
        config = SmtpConfig.query.get(smtp_id)
        if not config or config.user_id != current_user.id:
            flash('SMTP配置无效', 'danger')
            return render_template('send_mail.html', configs=configs)
        
        # 解析收件人
        recipient_list = [r.strip() for r in recipients.replace('\n', ',').replace(';', ',').split(',') if r.strip()]
        if not recipient_list:
            flash('请输入有效的收件人', 'danger')
            return render_template('send_mail.html', configs=configs)
        
        # 处理附件
        attachments = []
        files = request.files.getlist('attachments')
        for f in files:
            if f and f.filename:
                attachments.append((secure_filename(f.filename), f.mimetype, f.read()))
        
        # 发送
        log = MailLog(
            user_id=current_user.id, smtp_config_id=config.id,
            recipients=', '.join(recipient_list), subject=subject, body=body,
            is_html=is_html, status='pending'
        )
        
        try:
            m = get_mail_config(config)
            sender = config.username
            if config.sender_name:
                sender = f"{config.sender_name} <{config.username}>"
            
            msg = Message(subject, sender=sender, recipients=recipient_list)
            if is_html:
                msg.html = body
            else:
                msg.body = body
            
            for fname, fmime, fdata in attachments:
                msg.attach(fname, fmime, fdata)
            
            m.send(msg)
            log.status = 'sent'
            log.sent_at = datetime.utcnow()
            db.session.add(log)
            db.session.commit()
            flash(f'邮件发送成功！共发送给 {len(recipient_list)} 个收件人', 'success')
            return redirect(url_for('logs'))
        except Exception as e:
            log.status = 'failed'
            log.error_msg = str(e)
            log.sent_at = datetime.utcnow()
            db.session.add(log)
            db.session.commit()
            flash(f'发送失败：{str(e)}', 'danger')
            return render_template('send_mail.html', configs=configs)
    
    default_config = next((c for c in configs if c.is_default), configs[0])
    return render_template('send_mail.html', configs=configs, default_config=default_config)

# ----- 发送记录 -----

@app.route('/logs')
@login_required
def logs():
    page = request.args.get('page', 1, type=int)
    per_page = 20
    pagination = MailLog.query.filter_by(user_id=current_user.id).order_by(MailLog.sent_at.desc()).paginate(page=page, per_page=per_page, error_out=False)
    return render_template('logs.html', logs=pagination.items, pagination=pagination)

# ----- 管理员 -----

@app.route('/admin')
@admin_required
def admin():
    tab = request.args.get('tab', 'stats')
    if tab == 'stats':
        stats = {
            'users': User.query.count(),
            'active_users': User.query.filter_by(is_active=True).count(),
            'admins': User.query.filter_by(is_admin=True).count(),
            'total_sent': MailLog.query.count(),
            'success': MailLog.query.filter_by(status='sent').count(),
            'failed': MailLog.query.filter_by(status='failed').count(),
            'smtp_configs': SmtpConfig.query.count(),
        }
        return render_template('admin.html', tab=tab, stats=stats)
    elif tab == 'users':
        users = User.query.order_by(User.created_at.desc()).all()
        return render_template('admin.html', tab=tab, users=users)
    elif tab == 'logs':
        all_logs = MailLog.query.order_by(MailLog.sent_at.desc()).limit(100).all()
        return render_template('admin.html', tab=tab, all_logs=all_logs)
    elif tab == 'settings':
        reg_open = SystemSetting.get('registration_open', 'true')
        return render_template('admin.html', tab=tab, reg_open=reg_open)
    return render_template('admin.html', tab=tab)

@app.route('/admin/user/<int:uid>/toggle', methods=['POST'])
@admin_required
def admin_toggle_user(uid):
    user = User.query.get_or_404(uid)
    if user.id == current_user.id:
        flash('不能禁用自己', 'danger')
        return redirect(url_for('admin', tab='users'))
    user.is_active = not user.is_active
    db.session.commit()
    flash(f'用户 {user.username} 已{"启用" if user.is_active else "禁用"}', 'success')
    return redirect(url_for('admin', tab='users'))

@app.route('/admin/user/<int:uid>/admin', methods=['POST'])
@admin_required
def admin_toggle_admin(uid):
    user = User.query.get_or_404(uid)
    if user.id == current_user.id:
        flash('不能修改自己的管理员状态', 'danger')
        return redirect(url_for('admin', tab='users'))
    user.is_admin = not user.is_admin
    db.session.commit()
    flash(f'用户 {user.username} 管理员权限已{"开启" if user.is_admin else "关闭"}', 'success')
    return redirect(url_for('admin', tab='users'))

@app.route('/admin/user/<int:uid>/delete', methods=['POST'])
@admin_required
def admin_delete_user(uid):
    user = User.query.get_or_404(uid)
    if user.id == current_user.id:
        flash('不能删除自己', 'danger')
        return redirect(url_for('admin', tab='users'))
    SmtpConfig.query.filter_by(user_id=uid).delete()
    MailLog.query.filter_by(user_id=uid).delete()
    db.session.delete(user)
    db.session.commit()
    flash(f'用户 {user.username} 已删除', 'success')
    return redirect(url_for('admin', tab='users'))

@app.route('/admin/settings/registration', methods=['POST'])
@admin_required
def admin_toggle_registration():
    current_val = SystemSetting.get('registration_open', 'true')
    new_val = 'false' if current_val == 'true' else 'true'
    SystemSetting.set('registration_open', new_val)
    db.session.commit()
    flash(f'注册已{"开启" if new_val == "true" else "关闭"}', 'success')
    return redirect(url_for('admin', tab='settings'))

# ----- 初始化 -----

def init_db():
    with app.app_context():
        db.create_all()

if __name__ == '__main__':
    init_db()
    port = int(os.environ.get('PORT', 5000))
    app.run(host='0.0.0.0', port=port, debug=False)
