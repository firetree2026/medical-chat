-- MySQL 8.0+ 初始化脚本
-- 用法:
-- mysql -u root -p < mysql_schema.sql

CREATE DATABASE IF NOT EXISTS chat_medical
  DEFAULT CHARACTER SET utf8mb4
  DEFAULT COLLATE utf8mb4_0900_ai_ci;

USE chat_medical;

-- 1) 系统用户基础表
CREATE TABLE IF NOT EXISTS sys_users (
  id BIGINT PRIMARY KEY AUTO_INCREMENT,
  username VARCHAR(64) NOT NULL UNIQUE,
  password_hash VARCHAR(255) NOT NULL,
  role ENUM('patient', 'doctor', 'admin') NOT NULL DEFAULT 'patient',
  status TINYINT NOT NULL DEFAULT 1,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP
) ENGINE=InnoDB;

-- 2) 科室字典
CREATE TABLE IF NOT EXISTS base_departments (
  id BIGINT PRIMARY KEY AUTO_INCREMENT,
  code VARCHAR(32) NOT NULL UNIQUE,
  name VARCHAR(64) NOT NULL,
  description VARCHAR(255) NULL,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP
) ENGINE=InnoDB;

-- 3) 医生扩展
CREATE TABLE IF NOT EXISTS sys_doctors (
  id BIGINT PRIMARY KEY AUTO_INCREMENT,
  user_id BIGINT NOT NULL UNIQUE,
  title VARCHAR(64) NULL,
  department_id BIGINT NULL,
  expertise TEXT NULL,
  profile TEXT NULL,
  license_no VARCHAR(64) NULL,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  CONSTRAINT fk_doctor_user FOREIGN KEY (user_id) REFERENCES sys_users(id),
  CONSTRAINT fk_doctor_dept FOREIGN KEY (department_id) REFERENCES base_departments(id)
) ENGINE=InnoDB;

-- 4) 患者扩展
CREATE TABLE IF NOT EXISTS sys_patients (
  id BIGINT PRIMARY KEY AUTO_INCREMENT,
  user_id BIGINT NOT NULL UNIQUE,
  gender ENUM('male', 'female', 'other', 'unknown') DEFAULT 'unknown',
  birthday DATE NULL,
  blood_type ENUM('A', 'B', 'AB', 'O', 'unknown') DEFAULT 'unknown',
  allergies TEXT NULL,
  chronic_history TEXT NULL,
  occupation VARCHAR(64) NULL,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  CONSTRAINT fk_patient_user FOREIGN KEY (user_id) REFERENCES sys_users(id)
) ENGINE=InnoDB;

-- 5) 疾病知识库
CREATE TABLE IF NOT EXISTS med_diseases (
  id BIGINT PRIMARY KEY AUTO_INCREMENT,
  icd_code VARCHAR(32) NULL,
  name VARCHAR(128) NOT NULL,
  symptoms TEXT NULL,
  treatment_plan TEXT NULL,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  INDEX idx_disease_name (name),
  INDEX idx_icd_code (icd_code)
) ENGINE=InnoDB;

-- 6) 药品信息
CREATE TABLE IF NOT EXISTS med_drugs (
  id BIGINT PRIMARY KEY AUTO_INCREMENT,
  name VARCHAR(128) NOT NULL,
  specification VARCHAR(128) NULL,
  contraindications TEXT NULL,
  manufacturer VARCHAR(128) NULL,
  usage_text TEXT NULL,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  INDEX idx_drug_name (name)
) ENGINE=InnoDB;

-- 7) 药物相互作用
CREATE TABLE IF NOT EXISTS med_drug_interactions (
  id BIGINT PRIMARY KEY AUTO_INCREMENT,
  drug_a_id BIGINT NOT NULL,
  drug_b_id BIGINT NOT NULL,
  severity ENUM('low', 'medium', 'high', 'contraindicated') NOT NULL DEFAULT 'medium',
  interaction_desc TEXT NOT NULL,
  evidence_level ENUM('A', 'B', 'C', 'D') DEFAULT 'C',
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  CONSTRAINT fk_interaction_drug_a FOREIGN KEY (drug_a_id) REFERENCES med_drugs(id),
  CONSTRAINT fk_interaction_drug_b FOREIGN KEY (drug_b_id) REFERENCES med_drugs(id),
  UNIQUE KEY uk_drug_pair (drug_a_id, drug_b_id)
) ENGINE=InnoDB;

-- 8) 问诊会话主表
CREATE TABLE IF NOT EXISTS biz_consultations (
  id BIGINT PRIMARY KEY AUTO_INCREMENT,
  consultation_no VARCHAR(64) NOT NULL UNIQUE,
  patient_id BIGINT NOT NULL,
  doctor_id BIGINT NULL,
  started_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  ended_at DATETIME NULL,
  status ENUM('waiting', 'in_progress', 'completed', 'cancelled') NOT NULL DEFAULT 'waiting',
  triage_level ENUM('low', 'medium', 'high', 'critical') DEFAULT 'low',
  source ENUM('web', 'desktop', 'mobile') DEFAULT 'web',
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  CONSTRAINT fk_consult_patient FOREIGN KEY (patient_id) REFERENCES sys_patients(id),
  CONSTRAINT fk_consult_doctor FOREIGN KEY (doctor_id) REFERENCES sys_doctors(id),
  INDEX idx_consult_patient_time (patient_id, started_at),
  INDEX idx_consult_doctor_time (doctor_id, started_at)
) ENGINE=InnoDB;

-- 9) 对话日志
CREATE TABLE IF NOT EXISTS biz_chat_logs (
  id BIGINT PRIMARY KEY AUTO_INCREMENT,
  consultation_id BIGINT NOT NULL,
  sender_type ENUM('patient', 'doctor', 'ai', 'system') NOT NULL,
  sender_id BIGINT NULL,
  content MEDIUMTEXT NOT NULL,
  message_type ENUM('text', 'audio', 'image', 'system') NOT NULL DEFAULT 'text',
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  CONSTRAINT fk_chat_consult FOREIGN KEY (consultation_id) REFERENCES biz_consultations(id),
  INDEX idx_chat_consult_time (consultation_id, created_at)
) ENGINE=InnoDB;

-- 10) 电子病历
CREATE TABLE IF NOT EXISTS biz_medical_records (
  id BIGINT PRIMARY KEY AUTO_INCREMENT,
  consultation_id BIGINT NOT NULL UNIQUE,
  chief_complaint TEXT NULL,
  present_illness TEXT NULL,
  past_history TEXT NULL,
  diagnosis_result TEXT NULL,
  treatment_plan TEXT NULL,
  prescription_json JSON NULL,
  soap_json JSON NULL,
  created_by BIGINT NULL,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  CONSTRAINT fk_emr_consult FOREIGN KEY (consultation_id) REFERENCES biz_consultations(id),
  CONSTRAINT fk_emr_created_user FOREIGN KEY (created_by) REFERENCES sys_users(id)
) ENGINE=InnoDB;

-- 11) 预约挂号
CREATE TABLE IF NOT EXISTS biz_appointments (
  id BIGINT PRIMARY KEY AUTO_INCREMENT,
  appointment_no VARCHAR(64) NOT NULL UNIQUE,
  patient_id BIGINT NOT NULL,
  doctor_id BIGINT NOT NULL,
  department_id BIGINT NOT NULL,
  appointment_time DATETIME NOT NULL,
  status ENUM('booked', 'checked_in', 'cancelled', 'finished') NOT NULL DEFAULT 'booked',
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  CONSTRAINT fk_appt_patient FOREIGN KEY (patient_id) REFERENCES sys_patients(id),
  CONSTRAINT fk_appt_doctor FOREIGN KEY (doctor_id) REFERENCES sys_doctors(id),
  CONSTRAINT fk_appt_dept FOREIGN KEY (department_id) REFERENCES base_departments(id),
  INDEX idx_appt_doctor_time (doctor_id, appointment_time),
  INDEX idx_appt_patient_time (patient_id, appointment_time)
) ENGINE=InnoDB;

-- 12) 健康指标
CREATE TABLE IF NOT EXISTS biz_health_metrics (
  id BIGINT PRIMARY KEY AUTO_INCREMENT,
  patient_id BIGINT NOT NULL,
  metric_type VARCHAR(64) NOT NULL,
  metric_value DECIMAL(12,4) NOT NULL,
  unit VARCHAR(32) NOT NULL,
  sampled_at DATETIME NOT NULL,
  source ENUM('manual', 'device', 'imported') NOT NULL DEFAULT 'manual',
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  CONSTRAINT fk_metric_patient FOREIGN KEY (patient_id) REFERENCES sys_patients(id),
  INDEX idx_metric_patient_type_time (patient_id, metric_type, sampled_at)
) ENGINE=InnoDB;

-- 13) 向量索引映射
CREATE TABLE IF NOT EXISTS sys_vector_store (
  id BIGINT PRIMARY KEY AUTO_INCREMENT,
  biz_type VARCHAR(32) NOT NULL,
  biz_id BIGINT NOT NULL,
  chunk_id VARCHAR(128) NOT NULL,
  vector_db VARCHAR(32) NOT NULL DEFAULT 'chromadb',
  metadata_json JSON NULL,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  UNIQUE KEY uk_biz_chunk (biz_type, biz_id, chunk_id),
  INDEX idx_biz_ref (biz_type, biz_id)
) ENGINE=InnoDB;

-- 14) Prompt 模板管理
CREATE TABLE IF NOT EXISTS sys_model_prompts (
  id BIGINT PRIMARY KEY AUTO_INCREMENT,
  scene VARCHAR(64) NOT NULL,
  version VARCHAR(32) NOT NULL,
  template_content MEDIUMTEXT NOT NULL,
  temperature DECIMAL(3,2) DEFAULT 0.30,
  top_p DECIMAL(3,2) DEFAULT 0.80,
  is_active TINYINT NOT NULL DEFAULT 1,
  created_by BIGINT NULL,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  CONSTRAINT fk_prompt_user FOREIGN KEY (created_by) REFERENCES sys_users(id),
  UNIQUE KEY uk_prompt_scene_ver (scene, version),
  INDEX idx_prompt_scene_active (scene, is_active)
) ENGINE=InnoDB;

-- 15) 操作审计日志
CREATE TABLE IF NOT EXISTS sys_operation_logs (
  id BIGINT PRIMARY KEY AUTO_INCREMENT,
  user_id BIGINT NULL,
  module VARCHAR(64) NOT NULL,
  action VARCHAR(64) NOT NULL,
  target_type VARCHAR(64) NULL,
  target_id VARCHAR(64) NULL,
  detail_json JSON NULL,
  ip VARCHAR(64) NULL,
  user_agent VARCHAR(255) NULL,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  CONSTRAINT fk_oplog_user FOREIGN KEY (user_id) REFERENCES sys_users(id),
  INDEX idx_oplog_user_time (user_id, created_at),
  INDEX idx_oplog_module_time (module, created_at)
) ENGINE=InnoDB;

-- 16) 用户反馈 (RLHF 数据)
CREATE TABLE IF NOT EXISTS sys_feedbacks (
  id BIGINT PRIMARY KEY AUTO_INCREMENT,
  user_id BIGINT NULL,
  consultation_id BIGINT NULL,
  chat_log_id BIGINT NULL,
  score TINYINT NULL,
  feedback_text TEXT NULL,
  tag VARCHAR(64) NULL,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  CONSTRAINT fk_feedback_user FOREIGN KEY (user_id) REFERENCES sys_users(id),
  CONSTRAINT fk_feedback_consult FOREIGN KEY (consultation_id) REFERENCES biz_consultations(id),
  CONSTRAINT fk_feedback_chat FOREIGN KEY (chat_log_id) REFERENCES biz_chat_logs(id),
  INDEX idx_feedback_consult_time (consultation_id, created_at)
) ENGINE=InnoDB;

