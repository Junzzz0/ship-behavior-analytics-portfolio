import bcrypt
import click
from flask.cli import with_appcontext
from sqlalchemy.exc import IntegrityError

from .models import Company, Role, User, db


@click.command("create-demo-user")
@click.option("--username", required=True)
@click.option("--role", type=click.Choice(["admin", "supervisor", "company"]), required=True)
@click.option("--company-id", type=click.IntRange(min=1))
@with_appcontext
def create_demo_user(username, role, company_id):
    """Create an account in the configured local demo database."""
    username = username.strip()
    if not 1 <= len(username) <= 50:
        raise click.BadParameter("Use 1 to 50 characters.", param_hint="--username")
    if (role == "company") != (company_id is not None):
        raise click.UsageError("Provide --company-id for a company account only.")
    if company_id is not None and db.session.get(Company, company_id) is None:
        raise click.ClickException("Company not found. Load db/sample_data.sql first.")

    role_record = db.session.scalar(db.select(Role).filter_by(role_name=role))
    if role_record is None:
        raise click.ClickException("Role not found. Load db/sample_data.sql first.")
    if db.session.scalar(db.select(User).filter_by(username=username)) is not None:
        raise click.ClickException("That username already exists.")

    password = click.prompt("Choose a local password", hide_input=True, confirmation_prompt=True)
    encoded = password.encode("utf-8")
    if len(password) < 12 or len(encoded) > 72:
        raise click.ClickException("Use at least 12 characters and at most 72 UTF-8 bytes.")

    user = User(
        username=username,
        password_hash=bcrypt.hashpw(encoded, bcrypt.gensalt()).decode("ascii"),
        role_id=role_record.role_id,
        company_id=company_id,
        status="active",
    )
    db.session.add(user)
    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        raise click.ClickException("Could not create the account. Check the username and company.") from None
    click.echo(f"Created {role} account {username}.")
