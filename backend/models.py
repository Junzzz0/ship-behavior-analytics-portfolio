from datetime import datetime
from sqlalchemy.dialects.mysql import JSON
from flask_sqlalchemy import SQLAlchemy

db = SQLAlchemy()


class Company(db.Model):
    __tablename__ = "company"
    company_id = db.Column(db.Integer, primary_key=True)
    company_name = db.Column(db.String(200), unique=True, nullable=False)
    country = db.Column(db.String(50))
    phone = db.Column(db.String(20))
    email = db.Column(db.String(100))
    address = db.Column(db.Text)


class Role(db.Model):
    __tablename__ = "role"
    role_id = db.Column(db.Integer, primary_key=True)
    role_name = db.Column(db.String(50), unique=True, nullable=False)
    permissions = db.Column(JSON)


class User(db.Model):
    __tablename__ = "user"
    user_id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(50), unique=True, nullable=False)
    password_hash = db.Column(db.String(255), nullable=False)
    real_name = db.Column(db.String(100))
    email = db.Column(db.String(100), unique=True)
    role_id = db.Column(db.Integer, db.ForeignKey("role.role_id"))
    company_id = db.Column(db.Integer, db.ForeignKey("company.company_id"))
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    last_login = db.Column(db.DateTime)
    status = db.Column(db.String(20), default="启用")

    role = db.relationship(Role)
    company = db.relationship(Company)


class Ship(db.Model):
    __tablename__ = "ship"
    mmsi = db.Column(db.Integer, primary_key=True)
    imo_number = db.Column(db.String(10), unique=True)
    ship_name = db.Column(db.String(100), nullable=False)
    ship_type = db.Column(db.String(50))
    length = db.Column(db.Numeric(6, 2))
    width = db.Column(db.Numeric(6, 2))
    draught = db.Column(db.Numeric(5, 2))
    build_year = db.Column(db.Integer)
    company_id = db.Column(db.Integer, db.ForeignKey("company.company_id"))
    flag_country = db.Column(db.String(50))
    status = db.Column(db.String(20), default="在航")
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    company = db.relationship(Company)


class Port(db.Model):
    __tablename__ = "port"
    port_id = db.Column(db.Integer, primary_key=True)
    port_name = db.Column(db.String(100), nullable=False)
    country = db.Column(db.String(50))
    longitude = db.Column(db.Numeric(9, 6))
    latitude = db.Column(db.Numeric(9, 6))
    port_type = db.Column(db.String(50))
    berth_count = db.Column(db.Integer)
    water_depth = db.Column(db.Numeric(5, 2))
    # location = db.Column(db.Text)  # Spatial type - use longitude/latitude instead


class Route(db.Model):
    __tablename__ = "route"
    route_id = db.Column(db.Integer, primary_key=True)
    route_name = db.Column(db.String(100))
    start_port_id = db.Column(db.Integer, db.ForeignKey("port.port_id"))
    end_port_id = db.Column(db.Integer, db.ForeignKey("port.port_id"))
    route_type = db.Column(db.String(20))
    avg_duration_hours = db.Column(db.Integer)
    waypoints = db.Column(JSON)

    start_port = db.relationship(Port, foreign_keys=[start_port_id])
    end_port = db.relationship(Port, foreign_keys=[end_port_id])


class RestrictedArea(db.Model):
    __tablename__ = "restricted_area"
    area_id = db.Column(db.Integer, primary_key=True)
    area_name = db.Column(db.String(100))
    boundary = db.Column(db.Text)  # 使用空间查询时可改为专用类型
    restriction_type = db.Column(db.String(50))
    effective_time = db.Column(db.DateTime)
    expiry_time = db.Column(db.DateTime)


class TrajectoryPoint(db.Model):
    __tablename__ = "trajectory_point"
    __table_args__ = {"extend_existing": True}

    point_id = db.Column(db.BigInteger, primary_key=True)
    mmsi = db.Column(db.Integer, db.ForeignKey("ship.mmsi"), nullable=False)
    timestamp = db.Column("timestamp", db.DateTime, nullable=False, index=True)
    longitude = db.Column(db.Numeric(9, 6))
    latitude = db.Column(db.Numeric(9, 6))
    speed = db.Column(db.Numeric(5, 2))
    course = db.Column(db.Numeric(5, 2))
    heading = db.Column(db.Numeric(5, 2))
    nav_status = db.Column(db.String(50))
    # location = db.Column(db.Text)  # Spatial type - use longitude/latitude instead

    ship = db.relationship(Ship)


class PortCall(db.Model):
    __tablename__ = "port_call"
    record_id = db.Column(db.BigInteger, primary_key=True)
    mmsi = db.Column(db.Integer, db.ForeignKey("ship.mmsi"))
    port_id = db.Column(db.Integer, db.ForeignKey("port.port_id"))
    arrival_time = db.Column(db.DateTime, nullable=False)
    departure_time = db.Column(db.DateTime)
    duration_hours = db.Column(db.Numeric(6, 2))
    purpose = db.Column(db.String(50))

    ship = db.relationship(Ship)
    port = db.relationship(Port)


class Alert(db.Model):
    __tablename__ = "alert"
    alert_id = db.Column(db.BigInteger, primary_key=True)
    mmsi = db.Column(db.Integer, db.ForeignKey("ship.mmsi"))
    alert_type = db.Column(db.String(50), nullable=False)
    alert_time = db.Column(db.DateTime, nullable=False, index=True)
    longitude = db.Column(db.Numeric(9, 6))
    latitude = db.Column(db.Numeric(9, 6))
    severity = db.Column(db.String(20))
    status = db.Column(db.String(20), default="未处理")
    handler_id = db.Column(db.Integer, db.ForeignKey("user.user_id"))
    handle_time = db.Column(db.DateTime)
    description = db.Column(db.Text)

    ship = db.relationship(Ship)
    handler = db.relationship(User)


class ChatMessage(db.Model):
    """AI 聊天消息记录表"""
    __tablename__ = "chat_message"

    message_id = db.Column(db.BigInteger, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("user.user_id"), nullable=False)
    role = db.Column(db.String(20), nullable=False)  # 'user' 或 'assistant'
    content = db.Column(db.Text, nullable=False)
    timestamp = db.Column(db.DateTime, default=datetime.utcnow, index=True)

    # 关系
    user = db.relationship(User, backref="chat_messages")

