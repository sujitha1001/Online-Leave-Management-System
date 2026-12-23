CREATE DATABASE IF NOT EXISTS leaveapp;
USE leaveapp;
CREATE TABLE IF NOT EXISTS users (
    id_number    VARCHAR(20) PRIMARY KEY,
    name         VARCHAR(100),
    email        VARCHAR(100),
    password     VARCHAR(100),
    role         VARCHAR(20),
    parent_email VARCHAR(100) DEFAULT ''
);
CREATE TABLE IF NOT EXISTS leaves (
    id             INT AUTO_INCREMENT PRIMARY KEY,
    student_id     VARCHAR(20),
    student_name   VARCHAR(100),
    leave_type     VARCHAR(50),
    from_date      DATE,
    to_date        DATE,
    days           INT,
    reason         TEXT,
    status         VARCHAR(20) DEFAULT 'Pending',
    remark         VARCHAR(255) DEFAULT '',
    certificate    VARCHAR(255) DEFAULT '',
    parent_approval VARCHAR(20) DEFAULT 'N/A',
    applied_on     TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS leave_balance (
    student_id    VARCHAR(20) PRIMARY KEY,
    sick_total    INT DEFAULT 10,
    sick_used     INT DEFAULT 0,
    personal_total INT DEFAULT 6,
    personal_used  INT DEFAULT 0,
    emergency_total INT DEFAULT 4,
    emergency_used  INT DEFAULT 0,
    leave_year      INT DEFAULT 2025
);
CREATE TABLE IF NOT EXISTS attendance (
    id          INT AUTO_INCREMENT PRIMARY KEY,
    student_id  VARCHAR(20),
    att_date    DATE,
    status      VARCHAR(20) DEFAULT 'Present',
    note        VARCHAR(255) DEFAULT '',
    marked_on   TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UNIQUE KEY uq_student_date (student_id, att_date)
);
CREATE TABLE IF NOT EXISTS notification_reads (
    student_id  VARCHAR(20),
    leave_id    INT,
    read_on     TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (student_id, leave_id)
);
