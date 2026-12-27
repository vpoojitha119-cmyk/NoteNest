-- ============================================================
-- NoteNest – Student Notes Sharing Platform
-- MySQL 8.0+ Database Schema
-- ============================================================

CREATE DATABASE IF NOT EXISTS notenest_db
  CHARACTER SET utf8mb4
  COLLATE utf8mb4_unicode_ci;

USE notenest_db;

-- ------------------------------------------------------------
-- 1. Users Table (Students & Administrators)
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS users (
    id INT AUTO_INCREMENT PRIMARY KEY,
    full_name VARCHAR(120) NOT NULL,
    email VARCHAR(160) NOT NULL UNIQUE,
    password_hash VARCHAR(255) NOT NULL,
    role ENUM('student', 'admin') NOT NULL DEFAULT 'student',
    department VARCHAR(100) DEFAULT 'Computer Science',
    semester TINYINT UNSIGNED DEFAULT 1,
    bio VARCHAR(300) DEFAULT '',
    is_active TINYINT(1) NOT NULL DEFAULT 1,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    INDEX idx_users_role (role),
    INDEX idx_users_active (is_active)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ------------------------------------------------------------
-- 2. Subjects Table (Reference categories for dropdowns/filters)
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS subjects (
    id INT AUTO_INCREMENT PRIMARY KEY,
    name VARCHAR(100) NOT NULL UNIQUE,
    code VARCHAR(20) DEFAULT '',
    description VARCHAR(255) DEFAULT ''
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ------------------------------------------------------------
-- 3. Notes Table
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS notes (
    id INT AUTO_INCREMENT PRIMARY KEY,
    user_id INT NOT NULL,
    title VARCHAR(180) NOT NULL,
    description TEXT NOT NULL,
    subject VARCHAR(100) NOT NULL,
    semester TINYINT UNSIGNED NOT NULL,
    file_name VARCHAR(255) NOT NULL UNIQUE,
    original_filename VARCHAR(255) NOT NULL,
    file_size INT UNSIGNED NOT NULL,
    download_count INT UNSIGNED NOT NULL DEFAULT 0,
    is_approved TINYINT(1) NOT NULL DEFAULT 1,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    CONSTRAINT fk_notes_user
        FOREIGN KEY (user_id) REFERENCES users(id)
        ON DELETE CASCADE,
    INDEX idx_notes_subject (subject),
    INDEX idx_notes_semester (semester),
    INDEX idx_notes_created (created_at),
    INDEX idx_notes_approved (is_approved),
    INDEX idx_notes_downloads (download_count)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ------------------------------------------------------------
-- 4. Favorites Table (Student bookmarks)
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS favorites (
    id INT AUTO_INCREMENT PRIMARY KEY,
    user_id INT NOT NULL,
    note_id INT NOT NULL,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT fk_favorites_user
        FOREIGN KEY (user_id) REFERENCES users(id)
        ON DELETE CASCADE,
    CONSTRAINT fk_favorites_note
        FOREIGN KEY (note_id) REFERENCES notes(id)
        ON DELETE CASCADE,
    UNIQUE KEY uq_user_note_favorite (user_id, note_id),
    INDEX idx_favorites_user (user_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ------------------------------------------------------------
-- 5. Download Logs Table (Real analytics for dashboards)
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS download_logs (
    id INT AUTO_INCREMENT PRIMARY KEY,
    note_id INT NOT NULL,
    user_id INT NULL,
    downloaded_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT fk_downloads_note
        FOREIGN KEY (note_id) REFERENCES notes(id)
        ON DELETE CASCADE,
    CONSTRAINT fk_downloads_user
        FOREIGN KEY (user_id) REFERENCES users(id)
        ON DELETE SET NULL,
    INDEX idx_downloads_note (note_id),
    INDEX idx_downloads_date (downloaded_at)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ------------------------------------------------------------
-- 6. Content Reports Table (Admin moderation queue)
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS note_reports (
    id INT AUTO_INCREMENT PRIMARY KEY,
    note_id INT NOT NULL,
    reporter_id INT NOT NULL,
    reason VARCHAR(400) NOT NULL,
    status ENUM('pending', 'resolved', 'dismissed') NOT NULL DEFAULT 'pending',
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    resolved_at TIMESTAMP NULL DEFAULT NULL,
    CONSTRAINT fk_reports_note
        FOREIGN KEY (note_id) REFERENCES notes(id)
        ON DELETE CASCADE,
    CONSTRAINT fk_reports_user
        FOREIGN KEY (reporter_id) REFERENCES users(id)
        ON DELETE CASCADE,
    INDEX idx_reports_status (status)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ------------------------------------------------------------
-- Default Academic Subjects (Reference Data)
-- ------------------------------------------------------------
INSERT IGNORE INTO subjects (name, code, description) VALUES
    ('Data Structures & Algorithms', 'CS201', 'Arrays, linked lists, trees, graphs, sorting, and algorithm analysis'),
    ('Database Management Systems', 'CS301', 'Relational algebra, SQL, normalization, indexing, and transactions'),
    ('Operating Systems', 'CS302', 'Processes, scheduling, deadlocks, memory management, and file systems'),
    ('Computer Networks', 'CS303', 'OSI & TCP/IP models, routing, congestion control, and network security'),
    ('Web Development', 'CS304', 'HTML5, CSS3, JavaScript, REST APIs, Flask, and full-stack architecture'),
    ('Software Engineering', 'CS401', 'SDLC, Agile methodologies, UML modeling, testing, and maintenance'),
    ('Artificial Intelligence', 'CS402', 'Search algorithms, knowledge representation, planning, and reasoning'),
    ('Machine Learning', 'CS403', 'Supervised and unsupervised learning, neural networks, and model evaluation'),
    ('Mathematics', 'MA101', 'Calculus, linear algebra, probability, statistics, and discrete math'),
    ('Physics', 'PH101', 'Mechanics, electromagnetism, optics, and modern physics'),
    ('Digital Electronics', 'EC201', 'Logic gates, Boolean algebra, flip-flops, and sequential circuits'),
    ('Other', 'GEN01', 'General academic materials, lab manuals, and reference guides');
