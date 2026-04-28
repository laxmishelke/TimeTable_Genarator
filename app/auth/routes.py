from flask import render_template, redirect, url_for, flash, request
from flask_login import login_user, logout_user, login_required, current_user
from app.auth import auth_bp
from app.models import User
from app import db


@auth_bp.route('/')
@auth_bp.route('/login', methods=['GET', 'POST'])
def login():
    if current_user.is_authenticated:
        return _redirect_by_role(current_user.role)

    if request.method == 'POST':
        login_id = request.form.get('login_id', '').strip()
        password = request.form.get('password', '')
        role     = request.form.get('role', '')
        remember = bool(request.form.get('remember'))

        # Check by email OR roll_no
        user = User.query.filter((User.email == login_id) | (User.roll_no == login_id)).first()
        
        if user:
            if user.role != role:
                flash(f'Selection Error: This account is registered as a "{user.role.capitalize()}", but you picked "{role.capitalize()}". Check the buttons above.', 'danger')
            elif not user.check_password(password):
                flash('Incorrect Password. Make sure you typed the password correctly.', 'danger')
            else:
                login_user(user, remember=remember)
                flash(f'Welcome back, {user.name}!', 'success')
                next_page = request.args.get('next')
                if next_page:
                    return redirect(next_page)
                return _redirect_by_role(user.role)
        else:
            flash(f'User Found: No account exists for "{login_id}". Verify the email/roll number.', 'danger')

    return render_template('auth/login.html')


@auth_bp.route('/logout')
@login_required
def logout():
    logout_user()
    flash('You have been logged out.', 'info')
    return redirect(url_for('auth.login'))


def _redirect_by_role(role):
    if role == 'admin':
        return redirect(url_for('admin.dashboard'))
    elif role == 'teacher':
        return redirect(url_for('teacher.schedule'))
    else:
        return redirect(url_for('student.schedule'))
