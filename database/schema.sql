-- ============================================================================
-- Hospital College Admission Portal - PostgreSQL Schema
-- College Admission Portal Variant
-- ============================================================================

-- Drop tables if they exist (in dependency order)
DROP TABLE IF EXISTS audit_logs;
DROP TABLE IF EXISTS notifications;
DROP TABLE IF EXISTS merit_entries;
DROP TABLE IF EXISTS merit_lists;
DROP TABLE IF EXISTS documents;
DROP TABLE IF EXISTS applications;
DROP TABLE IF EXISTS courses;
DROP TABLE IF EXISTS applicants;
DROP TABLE IF EXISTS users;

-- ============================================================================
-- 1. USERS
-- ============================================================================
CREATE TABLE users (
    id SERIAL PRIMARY KEY,
    name VARCHAR(255) NOT NULL,
    email VARCHAR(255) UNIQUE NOT NULL,
    password_hash VARCHAR(255) NOT NULL,
    role VARCHAR(50) NOT NULL DEFAULT 'applicant' CHECK (role IN ('applicant', 'admin', 'verification_staff')),
    is_verified BOOLEAN DEFAULT FALSE,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

-- ============================================================================
-- 2. APPLICANTS (profile details linked to a user account)
-- ============================================================================
CREATE TABLE applicants (
    id SERIAL PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    phone VARCHAR(20),
    date_of_birth DATE,
    gender VARCHAR(20),
    address TEXT,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

-- ============================================================================
-- 3. COURSES (available programs with seat capacity and eligibility)
-- ============================================================================
CREATE TABLE courses (
    id SERIAL PRIMARY KEY,
    course_name VARCHAR(255) NOT NULL,
    course_code VARCHAR(50) UNIQUE NOT NULL,
    eligibility_rule TEXT,
    seat_capacity INTEGER NOT NULL DEFAULT 0,
    description TEXT,
    is_active BOOLEAN DEFAULT TRUE,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

-- ============================================================================
-- 4. APPLICATIONS (multi-step application records)
-- ============================================================================
CREATE TABLE applications (
    id SERIAL PRIMARY KEY,
    applicant_id INTEGER NOT NULL REFERENCES applicants(id) ON DELETE CASCADE,
    course_id INTEGER NOT NULL REFERENCES courses(id) ON DELETE CASCADE,
    status VARCHAR(50) NOT NULL DEFAULT 'draft' CHECK (status IN (
        'draft', 'submitted', 'under_verification', 'verified', 'rejected',
        'selected', 'waiting', 'admitted'
    )),
    personal_details JSONB,
    academic_details JSONB,
    preferences JSONB,
    submitted_at TIMESTAMP WITH TIME ZONE,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

-- ============================================================================
-- 5. DOCUMENTS (uploaded documents linked to an application)
-- ============================================================================
CREATE TABLE documents (
    id SERIAL PRIMARY KEY,
    application_id INTEGER NOT NULL REFERENCES applications(id) ON DELETE CASCADE,
    document_type VARCHAR(100) NOT NULL, -- e.g., 'marksheet', 'id_proof', 'entrance_scorecard'
    original_filename VARCHAR(255) NOT NULL,
    storage_key VARCHAR(255) NOT NULL,   -- path/filename in storage
    file_size INTEGER,
    mime_type VARCHAR(100),
    verification_status VARCHAR(50) NOT NULL DEFAULT 'pending' CHECK (verification_status IN ('pending', 'approved', 'rejected', 're_upload_requested')),
    rejection_reason TEXT,
    uploaded_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    verified_at TIMESTAMP WITH TIME ZONE,
    verified_by INTEGER REFERENCES users(id)
);

-- ============================================================================
-- 6. MERIT_LISTS (published merit lists per course/round)
-- ============================================================================
CREATE TABLE merit_lists (
    id SERIAL PRIMARY KEY,
    course_id INTEGER NOT NULL REFERENCES courses(id) ON DELETE CASCADE,
    round INTEGER NOT NULL DEFAULT 1,
    version INTEGER NOT NULL DEFAULT 1,
    published_at TIMESTAMP WITH TIME ZONE,
    status VARCHAR(50) NOT NULL DEFAULT 'provisional' CHECK (status IN ('provisional', 'final')),
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

-- ============================================================================
-- 7. MERIT_ENTRIES (applicant ranking within a merit list)
-- ============================================================================
CREATE TABLE merit_entries (
    id SERIAL PRIMARY KEY,
    merit_list_id INTEGER NOT NULL REFERENCES merit_lists(id) ON DELETE CASCADE,
    application_id INTEGER NOT NULL REFERENCES applications(id) ON DELETE CASCADE,
    score NUMERIC(10, 2) NOT NULL,
    rank INTEGER NOT NULL,
    allocation_status VARCHAR(50) NOT NULL DEFAULT 'pending' CHECK (allocation_status IN ('pending', 'selected', 'waiting', 'rejected')),
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

-- ============================================================================
-- 8. NOTIFICATIONS (email/SMS notifications to users)
-- ============================================================================
CREATE TABLE notifications (
    id SERIAL PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    message TEXT NOT NULL,
    message_type VARCHAR(50) NOT NULL DEFAULT 'email' CHECK (message_type IN ('email', 'sms', 'in_app')),
    status VARCHAR(50) NOT NULL DEFAULT 'pending' CHECK (status IN ('pending', 'sent', 'failed')),
    sent_at TIMESTAMP WITH TIME ZONE,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

-- ============================================================================
-- 9. AUDIT_LOGS (audit trail of administrative actions)
-- ============================================================================
CREATE TABLE audit_logs (
    id SERIAL PRIMARY KEY,
    actor_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
    action VARCHAR(255) NOT NULL,
    record_type VARCHAR(100) NOT NULL,
    record_id INTEGER,
    details TEXT,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

-- ============================================================================
-- INDEXES for performance
-- ============================================================================
CREATE INDEX idx_applications_status ON applications(status);
CREATE INDEX idx_applications_course ON applications(course_id);
CREATE INDEX idx_applications_applicant ON applications(applicant_id);
CREATE INDEX idx_documents_application ON documents(application_id);
CREATE INDEX idx_documents_status ON documents(verification_status);
CREATE INDEX idx_merit_entries_list ON merit_entries(merit_list_id);
CREATE INDEX idx_merit_entries_app ON merit_entries(application_id);
CREATE INDEX idx_audit_logs_actor ON audit_logs(actor_id);
CREATE INDEX idx_notifications_user ON notifications(user_id);

-- ============================================================================
-- SEED DATA: default admin user (password: admin123)
-- ============================================================================
-- Note: In production, change this password immediately.
INSERT INTO users (name, email, password_hash, role, is_verified)
VALUES (
    'System Administrator',
    'admin@admissionportal.edu',
    '$2b$10$92IXUNpkjO0rOQ5byMi.Ye4oKoEa3Ro9llC/.og/at2.uheWG/igi', -- bcrypt of 'admin123'
    'admin',
    TRUE
);

INSERT INTO courses (course_name, course_code, eligibility_rule, seat_capacity, description)
VALUES
    ('Bachelor of Science in Computer Science', 'BSCS-101', 'Minimum 60% in 12th grade with Mathematics', 50, 'Undergraduate program in Computer Science'),
    ('Bachelor of Commerce', 'BCOM-102', 'Minimum 55% in 12th grade', 40, 'Undergraduate program in Commerce'),
    ('Bachelor of Arts in Psychology', 'BAPSY-103', 'Minimum 50% in 12th grade', 30, 'Undergraduate program in Psychology'),
    ('Bachelor of Technology in Computer Science', 'BTECH-CS-104', 'Minimum 75% in 12th grade with Physics, Chemistry, Mathematics', 60, 'Engineering program in Computer Science');

SELECT 'Schema created successfully. Seed data inserted.' AS message;
