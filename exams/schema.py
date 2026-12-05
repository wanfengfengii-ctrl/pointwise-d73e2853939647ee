def initialize_office_exam_schema(connection):
    connection.executescript('''
        CREATE TABLE IF NOT EXISTS exams (
            round_id TEXT PRIMARY KEY REFERENCES rounds (round_id),
            learner_id TEXT NOT NULL,
            console_id TEXT NOT NULL,
            explanation TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS exam_requests (
            round_id TEXT NOT NULL,
            kind TEXT NOT NULL CHECK (kind IN ('prepare', 'office_submit')),
            request_id TEXT NOT NULL,
            learner_id TEXT NOT NULL,
            params_json TEXT NOT NULL,
            status TEXT NOT NULL CHECK (status IN ('pending', 'done')),
            result_json TEXT NOT NULL,
            PRIMARY KEY (round_id, kind, request_id)
        );
        CREATE TABLE IF NOT EXISTS exam_answers (
            round_id TEXT PRIMARY KEY,
            answer_id TEXT NOT NULL UNIQUE,
            learner_id TEXT NOT NULL,
            request_id TEXT NOT NULL,
            answer TEXT NOT NULL,
            source TEXT NOT NULL CHECK (source IN ('office', 'console'))
        );
        CREATE TABLE IF NOT EXISTS exam_reveals (
            round_id TEXT PRIMARY KEY,
            receipt_id TEXT NOT NULL UNIQUE,
            learner_id TEXT NOT NULL,
            console_id TEXT NOT NULL,
            request_id TEXT NOT NULL,
            answer_id TEXT NOT NULL,
            explanation TEXT NOT NULL
        );
    ''')


def initialize_console_exam_schema(connection):
    connection.executescript('''
        CREATE TABLE IF NOT EXISTS exam_packs (
            round_id TEXT PRIMARY KEY,
            learner_id TEXT NOT NULL,
            console_id TEXT NOT NULL,
            explanation TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS exam_requests (
            round_id TEXT NOT NULL,
            kind TEXT NOT NULL CHECK (kind IN ('site_submit', 'reveal')),
            request_id TEXT NOT NULL,
            learner_id TEXT NOT NULL,
            console_id TEXT NOT NULL,
            params_json TEXT NOT NULL,
            status TEXT NOT NULL CHECK (status IN ('pending', 'done')),
            result_json TEXT NOT NULL,
            PRIMARY KEY (round_id, kind, request_id)
        );
        CREATE TABLE IF NOT EXISTS exam_answers (
            round_id TEXT PRIMARY KEY,
            answer_id TEXT NOT NULL UNIQUE,
            learner_id TEXT NOT NULL,
            request_id TEXT NOT NULL,
            answer TEXT NOT NULL,
            source TEXT NOT NULL CHECK (source IN ('office', 'console'))
        );
        CREATE TABLE IF NOT EXISTS exam_reveals (
            round_id TEXT PRIMARY KEY,
            receipt_id TEXT NOT NULL UNIQUE,
            learner_id TEXT NOT NULL,
            console_id TEXT NOT NULL,
            request_id TEXT NOT NULL,
            answer_id TEXT NOT NULL,
            explanation TEXT NOT NULL
        );
    ''')
