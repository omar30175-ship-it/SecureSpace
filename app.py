from flask import Flask, render_template, request, redirect, url_for, flash, session
from flask_sqlalchemy import SQLAlchemy
from sqlalchemy.exc import SQLAlchemyError
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename
from functools import wraps
from datetime import datetime, timezone
import os
import uuid

app = Flask(__name__)
app.config["SECRET_KEY"] = os.environ.get("SECRET_KEY", "change-this-secret-key")
database_url = os.environ.get("DATABASE_URL", "sqlite:///users.db")
if database_url.startswith("postgres://"):
    database_url = database_url.replace("postgres://", "postgresql+psycopg://", 1)
elif database_url.startswith("postgresql://"):
    database_url = database_url.replace("postgresql://", "postgresql+psycopg://", 1)
app.config["SQLALCHEMY_DATABASE_URI"] = database_url
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False
app.config["MAX_CONTENT_LENGTH"] = 5 * 1024 * 1024
app.config["UPLOAD_FOLDER"] = os.path.join(app.root_path, "static", "uploads")
ALLOWED_IMAGE_EXTENSIONS = {"jpg", "jpeg", "png", "webp"}

db = SQLAlchemy(app)


class User(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=False)
    password_hash = db.Column(db.String(255), nullable=False)
    posts = db.relationship("Post", back_populates="author")


class Post(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    content = db.Column(db.String(2000), nullable=False, default="")
    image_filename = db.Column(db.String(255))
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    author = db.relationship("User", back_populates="posts")


def login_required(view):
    @wraps(view)
    def wrapped_view(*args, **kwargs):
        if "user_id" not in session:
            flash("سجّل الدخول أولاً للوصول إلى هذه الصفحة.", "error")
            return redirect(url_for("login"))
        return view(*args, **kwargs)
    return wrapped_view


@app.route("/")
def home():
    if "user_id" in session:
        user = db.session.get(User, session["user_id"])
        if user is None:
            session.clear()
            flash("انتهت صلاحية جلستك، سجّل الدخول مرة أخرى.", "error")
            return redirect(url_for("login"))
        posts = Post.query.order_by(Post.created_at.desc(), Post.id.desc()).all()
        return render_template("dashboard.html", user=user, posts=posts)
    return redirect(url_for("login"))


@app.route("/posts", methods=["POST"])
@login_required
def create_post():
    content = request.form.get("content", "").strip()
    image = request.files.get("image")
    image_filename = None

    if len(content) > 2000:
        flash("يجب ألا يتجاوز نص المنشور 2000 حرف.", "error")
        return redirect(url_for("home"))

    if image and image.filename:
        safe_name = secure_filename(image.filename)
        extension = safe_name.rsplit(".", 1)[-1].lower() if "." in safe_name else ""
        if extension not in ALLOWED_IMAGE_EXTENSIONS:
            flash("صيغة الصورة غير مدعومة. استخدم JPG أو PNG أو WEBP.", "error")
            return redirect(url_for("home"))
        image_filename = f"{uuid.uuid4().hex}.{extension}"
    elif not content:
        flash("اكتب نصاً أو أرفق صورة قبل النشر.", "error")
        return redirect(url_for("home"))

    post = Post(
        content=content,
        image_filename=image_filename,
        user_id=session["user_id"],
    )
    image_path = None
    try:
        if image_filename:
            os.makedirs(app.config["UPLOAD_FOLDER"], exist_ok=True)
            image_path = os.path.join(app.config["UPLOAD_FOLDER"], image_filename)
            image.save(image_path)
        db.session.add(post)
        db.session.commit()
    except (OSError, SQLAlchemyError):
        db.session.rollback()
        if image_path and os.path.exists(image_path):
            try:
                os.remove(image_path)
            except OSError:
                app.logger.exception("Could not remove an image after a failed post")
        app.logger.exception("Could not create post")
        flash("تعذر نشر المنشور الآن. حاول مرة أخرى.", "error")
        return redirect(url_for("home"))

    flash("تم نشر منشورك.", "success")
    return redirect(url_for("home"))


@app.errorhandler(413)
def request_entity_too_large(_error):
    flash("حجم الصورة يتجاوز الحد المسموح (5 ميجابايت).", "error")
    return redirect(url_for("home"))


@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")

        if not username or not email or not password:
            flash("فضلاً عبّئ جميع الحقول.", "error")
        elif len(password) < 8:
            flash("كلمة المرور يجب أن تكون 8 أحرف على الأقل.", "error")
        elif User.query.filter_by(username=username).first():
            flash("اسم المستخدم مستخدم بالفعل.", "error")
        elif User.query.filter_by(email=email).first():
            flash("البريد الإلكتروني مسجل بالفعل.", "error")
        else:
            user = User(
                username=username,
                email=email,
                password_hash=generate_password_hash(password)
            )
            db.session.add(user)
            db.session.commit()
            session["user_id"] = user.id
            flash("تم إنشاء حسابك بنجاح!", "success")
            return redirect(url_for("home"))

    return render_template("register.html")


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        user = User.query.filter_by(email=email).first()

        if user and check_password_hash(user.password_hash, password):
            session.clear()
            session["user_id"] = user.id
            flash("أهلاً بعودتك!", "success")
            return redirect(url_for("home"))

        flash("البريد الإلكتروني أو كلمة المرور غير صحيحة.", "error")

    return render_template("login.html")


@app.route("/logout")
def logout():
    session.clear()
    flash("تم تسجيل الخروج.", "success")
    return redirect(url_for("login"))


with app.app_context():
    db.create_all()


if __name__ == "__main__":
    app.run(debug=True)
