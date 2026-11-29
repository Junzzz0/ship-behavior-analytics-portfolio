-- MySQL 8+ schema for 智能船舶行为分析系统
-- 运行方式：mysql -u root -p < db/schema.sql
CREATE DATABASE IF NOT EXISTS ship_behavior
  DEFAULT CHARACTER SET utf8mb4
  DEFAULT COLLATE utf8mb4_unicode_ci;
USE ship_behavior;

SET FOREIGN_KEY_CHECKS = 0;

DROP TABLE IF EXISTS alert;
DROP TABLE IF EXISTS port_call;
DROP TABLE IF EXISTS trajectory_point;
DROP TABLE IF EXISTS restricted_area;
DROP TABLE IF EXISTS route;
DROP TABLE IF EXISTS port;
DROP TABLE IF EXISTS ship;
DROP TABLE IF EXISTS `user`;
DROP TABLE IF EXISTS role;
DROP TABLE IF EXISTS company;
DROP TABLE IF EXISTS chat_message;

SET FOREIGN_KEY_CHECKS = 1;

-- 公司
CREATE TABLE company (
  company_id INT AUTO_INCREMENT PRIMARY KEY,
  company_name VARCHAR(200) UNIQUE NOT NULL,
  country VARCHAR(50),
  phone VARCHAR(20),
  email VARCHAR(100),
  address TEXT
) ENGINE=InnoDB;

-- 角色
CREATE TABLE role (
  role_id INT AUTO_INCREMENT PRIMARY KEY,
  role_name VARCHAR(50) UNIQUE NOT NULL,
  permissions JSON
) ENGINE=InnoDB;

-- 用户
CREATE TABLE `user` (
  user_id INT AUTO_INCREMENT PRIMARY KEY,
  username VARCHAR(50) UNIQUE NOT NULL,
  password_hash VARCHAR(255) NOT NULL,
  real_name VARCHAR(100),
  email VARCHAR(100) UNIQUE,
  role_id INT,
  company_id INT,
  created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
  last_login DATETIME,
  status VARCHAR(20) DEFAULT 'active',
  CONSTRAINT fk_user_role FOREIGN KEY (role_id) REFERENCES role(role_id),
  CONSTRAINT fk_user_company FOREIGN KEY (company_id) REFERENCES company(company_id)
) ENGINE=InnoDB;

-- 船舶
CREATE TABLE ship (
  mmsi INT PRIMARY KEY,
  imo_number VARCHAR(10) UNIQUE,
  ship_name VARCHAR(100) NOT NULL,
  ship_type VARCHAR(50),
  length DECIMAL(6,2),
  width DECIMAL(6,2),
  draught DECIMAL(5,2),
  build_year INT,
  company_id INT,
  flag_country VARCHAR(50),
  status VARCHAR(20) DEFAULT 'sailing',
  created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
  CONSTRAINT fk_ship_company FOREIGN KEY (company_id) REFERENCES company(company_id)
) ENGINE=InnoDB;

-- 港口
CREATE TABLE port (
  port_id INT AUTO_INCREMENT PRIMARY KEY,
  port_name VARCHAR(100) NOT NULL,
  country VARCHAR(50),
  longitude DECIMAL(9,6),
  latitude DECIMAL(9,6),
  port_type VARCHAR(50),
  berth_count INT,
  water_depth DECIMAL(5,2),
  location POINT SRID 4326 NOT NULL,
  SPATIAL INDEX idx_port_location (location)
) ENGINE=InnoDB;

-- 航线
CREATE TABLE route (
  route_id INT AUTO_INCREMENT PRIMARY KEY,
  route_name VARCHAR(100),
  start_port_id INT,
  end_port_id INT,
  route_type VARCHAR(20),
  avg_duration_hours INT,
  waypoints JSON,
  CONSTRAINT fk_route_start FOREIGN KEY (start_port_id) REFERENCES port(port_id),
  CONSTRAINT fk_route_end FOREIGN KEY (end_port_id) REFERENCES port(port_id)
) ENGINE=InnoDB;

-- 禁航区
CREATE TABLE restricted_area (
  area_id INT AUTO_INCREMENT PRIMARY KEY,
  area_name VARCHAR(100),
  boundary POLYGON SRID 4326 NOT NULL,
  restriction_type VARCHAR(50),
  effective_time DATETIME,
  expiry_time DATETIME,
  SPATIAL INDEX idx_boundary (boundary)
) ENGINE=InnoDB;

-- 轨迹点（可选按天分区，这里先使用单表以便快速运行）
CREATE TABLE trajectory_point (
  point_id BIGINT AUTO_INCREMENT,
  mmsi INT NOT NULL,
  `timestamp` DATETIME NOT NULL,
  longitude DECIMAL(9,6),
  latitude DECIMAL(9,6),
  speed DECIMAL(5,2),
  course DECIMAL(5,2),
  heading DECIMAL(5,2),
  nav_status VARCHAR(50),
  location POINT SRID 4326 NOT NULL,
  PRIMARY KEY (point_id),
  CONSTRAINT fk_traj_ship FOREIGN KEY (mmsi) REFERENCES ship(mmsi) ON DELETE CASCADE,
  INDEX idx_traj_mmsi_time (mmsi, `timestamp`),
  SPATIAL INDEX idx_traj_location (location)
) ENGINE=InnoDB;

-- 进出港记录
CREATE TABLE port_call (
  record_id BIGINT AUTO_INCREMENT PRIMARY KEY,
  mmsi INT,
  port_id INT,
  arrival_time DATETIME NOT NULL,
  departure_time DATETIME,
  duration_hours DECIMAL(6,2),
  purpose VARCHAR(50),
  CONSTRAINT fk_call_ship FOREIGN KEY (mmsi) REFERENCES ship(mmsi),
  CONSTRAINT fk_call_port FOREIGN KEY (port_id) REFERENCES port(port_id),
  INDEX idx_port_time (port_id, arrival_time)
) ENGINE=InnoDB;

-- 告警
CREATE TABLE alert (
  alert_id BIGINT AUTO_INCREMENT PRIMARY KEY,
  mmsi INT,
  alert_type VARCHAR(50) NOT NULL,
  alert_time DATETIME NOT NULL,
  longitude DECIMAL(9,6),
  latitude DECIMAL(9,6),
  severity VARCHAR(20),
  status VARCHAR(20) DEFAULT 'pending',
  handler_id INT,
  handle_time DATETIME,
  description TEXT,
  CONSTRAINT fk_alert_ship FOREIGN KEY (mmsi) REFERENCES ship(mmsi),
  CONSTRAINT fk_alert_user FOREIGN KEY (handler_id) REFERENCES `user`(user_id),
  INDEX idx_alert_time (alert_time),
  INDEX idx_alert_pending (mmsi, alert_time, status)
) ENGINE=InnoDB;

-- AI 聊天消息记录表
CREATE TABLE chat_message (
  message_id BIGINT AUTO_INCREMENT PRIMARY KEY,
  user_id INT NOT NULL,
  role ENUM('user', 'assistant') NOT NULL,
  content TEXT NOT NULL,
  timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  CONSTRAINT fk_chat_user FOREIGN KEY (user_id) REFERENCES `user`(user_id) ON DELETE CASCADE,
  INDEX idx_user_timestamp (user_id, timestamp)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;


-- 触发器：禁航区入侵自动告警
DROP TRIGGER IF EXISTS trg_restricted_area_alert;
DELIMITER //
CREATE TRIGGER trg_restricted_area_alert
AFTER INSERT ON trajectory_point
FOR EACH ROW
BEGIN
  DECLARE area_name VARCHAR(100);
  SELECT ra.area_name INTO area_name
  FROM restricted_area ra
  WHERE ST_Contains(ra.boundary, NEW.location)
    AND (ra.effective_time IS NULL OR ra.effective_time <= NEW.`timestamp`)
    AND (ra.expiry_time IS NULL OR ra.expiry_time > NEW.`timestamp`)
  LIMIT 1;

  IF area_name IS NOT NULL THEN
    INSERT INTO alert (mmsi, alert_type, alert_time, longitude, latitude, severity, status, description)
    VALUES (NEW.mmsi, 'restricted_area', NEW.`timestamp`, NEW.longitude, NEW.latitude, 'high', 'pending',
            CONCAT('Ship entered restricted area: ', area_name));
  END IF;
END//
DELIMITER ;

-- 触发器：自动计算停泊时长
DROP TRIGGER IF EXISTS trg_calc_duration;
DELIMITER //
CREATE TRIGGER trg_calc_duration
BEFORE INSERT ON port_call
FOR EACH ROW
BEGIN
  IF NEW.departure_time IS NOT NULL THEN
    SET NEW.duration_hours = TIMESTAMPDIFF(SECOND, NEW.arrival_time, NEW.departure_time) / 3600;
  END IF;
END//
DELIMITER ;

-- 脱敏视图
CREATE OR REPLACE VIEW public_ship_view AS
SELECT
  mmsi,
  ship_name,
  ship_type,
  length,
  flag_country,
  CASE WHEN status = 'sailing' THEN 'sailing' ELSE 'other' END AS status
FROM ship;
