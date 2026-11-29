-- MySQL 示例数据与自动生成脚本
-- 运行方式：mysql --default-character-set=utf8mb4 -u root -p < db/sample_data.sql

SET NAMES utf8mb4;
SET CHARACTER SET utf8mb4;

USE ship_behavior;

-- 基础数据
INSERT IGNORE INTO company (company_name, country, phone, email)
VALUES 
  ('示例海运公司一', '中国', NULL, 'fleet-one@example.com'),
  ('示例海运公司二', '丹麦', NULL, 'fleet-two@example.com');

INSERT IGNORE INTO role (role_name, permissions)
VALUES
  ('admin', JSON_OBJECT('all', JSON_ARRAY('*'))),
  ('supervisor', JSON_OBJECT('ship', JSON_ARRAY('read'), 'alert', JSON_ARRAY('read','write'), 'trajectory', JSON_ARRAY('read'))),
  ('company', JSON_OBJECT('ship', JSON_ARRAY('read','write'), 'trajectory', JSON_ARRAY('read'), 'alert', JSON_ARRAY('read'))),
  ('public', JSON_OBJECT('public', JSON_ARRAY('read')));

INSERT IGNORE INTO port (port_name, country, longitude, latitude, port_type, berth_count, water_depth, location)
VALUES
  ('上海港', '中国', 121.491, 31.241, '货运', 30, 16.5, ST_SRID(POINT(121.491, 31.241), 4326)),
  ('洛杉矶港', '美国', -118.266, 33.732, '货运', 25, 15.0, ST_SRID(POINT(-118.266, 33.732), 4326));

INSERT IGNORE INTO route (route_name, start_port_id, end_port_id, route_type, avg_duration_hours, waypoints)
VALUES
  ('上海-洛杉矶', 1, 2, '定期', 380, '[{"lon":121.5,"lat":31.2},{"lon":130.0,"lat":35.0},{"lon":-140.0,"lat":35.0},{"lon":-118.3,"lat":33.7}]');

INSERT IGNORE INTO restricted_area (area_name, boundary, restriction_type, effective_time)
VALUES
  ('示例临时海事管制区', ST_GeomFromText('POLYGON((30 122, 30 123, 31 123, 31 122, 30 122))', 4326), '临时管制', NOW() - INTERVAL 7 DAY);

INSERT IGNORE INTO ship (mmsi, imo_number, ship_name, ship_type, length, width, draught, build_year, company_id, flag_country, status)
VALUES
  (413123456, 'IMO1234567', '东方之星', '货船', 225.5, 32.2, 12.3, 2018, 1, '中国', 'sailing'),
  (219876543, 'IMO7654321', '北海蓝', '油轮', 280.0, 45.0, 14.0, 2016, 2, '丹麦', 'sailing');

INSERT IGNORE INTO trajectory_point (mmsi, `timestamp`, longitude, latitude, speed, course, heading, nav_status, location)
VALUES
  (413123456, NOW() - INTERVAL 30 MINUTE, 121.8, 31.0, 12.5, 90.0, 88.0, 'under_way', ST_SRID(POINT(121.8, 31.0), 4326)),
  (413123456, NOW() - INTERVAL 20 MINUTE, 122.4, 30.6, 12.8, 92.0, 90.0, 'under_way', ST_SRID(POINT(122.4, 30.6), 4326)),
  (219876543, NOW() - INTERVAL 25 MINUTE, 122.2, 30.8, 5.0, 85.0, 84.0, 'moored', ST_SRID(POINT(122.2, 30.8), 4326));

INSERT IGNORE INTO port_call (mmsi, port_id, arrival_time, departure_time, purpose)
VALUES
  (413123456, 1, NOW() - INTERVAL 2 DAY, NOW() - INTERVAL 1 DAY, '装货'),
  (219876543, 2, NOW() - INTERVAL 3 DAY, NOW() - INTERVAL 2 DAY, '卸货');

-- 批量生成上千条数据
DROP PROCEDURE IF EXISTS seed_demo_data;
DELIMITER //
CREATE PROCEDURE seed_demo_data(IN ship_count INT, IN traj_per_ship INT)
BEGIN
  DECLARE i INT DEFAULT 1;
  DECLARE j INT;
  DECLARE base_mmsi INT DEFAULT 600000000;
  WHILE i <= ship_count DO
    SET @mmsi = base_mmsi + i;
    INSERT IGNORE INTO ship (mmsi, ship_name, ship_type, length, width, draught, build_year, company_id, flag_country, status)
    VALUES (@mmsi, CONCAT('模拟船', i), IF(i % 2 = 0, '货船', '油轮'), 200 + RAND()*50, 30 + RAND()*10, 10 + RAND()*3, 2010 + (i % 10), IF(i % 2 = 0, 1, 2), '中国', 'sailing');

    SET j = 1;
    WHILE j <= traj_per_ship DO
      SET @lon = 121.5 + RAND() * 3.5;  -- 东海海域: 121.5~125
      SET @lat = 28 + RAND() * 4;       -- 纬度: 28~32
      SET @ts = DATE_SUB(NOW(), INTERVAL (i + j) MINUTE);
      INSERT INTO trajectory_point (mmsi, `timestamp`, longitude, latitude, speed, course, heading, nav_status, location)
      VALUES (@mmsi, @ts, @lon, @lat, 8 + RAND()*6, RAND()*360, RAND()*360, 'under_way', ST_SRID(POINT(@lon, @lat), 4326));
      SET j = j + 1;
    END WHILE;
    SET i = i + 1;
  END WHILE;
END//
DELIMITER ;

-- 默认生成 200 艘船、每艘 20 条轨迹（共 4000+ 轨迹点）
CALL seed_demo_data(200, 20);
