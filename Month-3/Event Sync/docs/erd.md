# EventSync — Entity Relationship Diagram

## Overview

Normalized relational model using SQLite with SQLAlchemy ORM. All tables have timestamps (`created_at`, `updated_at`) for auditability.

## ER Diagram (Mermaid syntax)

```mermaid
erDiagram
    USER ||--|{ CHECKIN : checked_in_by
    USER ||--|{ AUDIT_ENTRY : actor
    USER ||--|{ CHECKIN_TOKEN : participant_id
    USER {|--
    User {
        int id PK
        varchar username UNIQUE
        varchar password_hash
        varchar role          "organizer | checker | participant"
        boolean is_active
        datetime created_at
        datetime updated_at
    }

    EVENT ||--|{ SESSION : event_id
    EVENT {
        int id PK
        varchar name
        text description
        varchar venue       "optional (do not store home addresses)"
        datetime starts_at
        datetime ends_at
        varchar status      "draft | published | completed | cancelled"
        int created_by FK
        datetime created_at
        datetime updated_at
    }

    SESSION ||--|{ CHECKIN : session_id
    SESSION ||--|{ CHECKIN_TOKEN : NULL (via event) "
    Session {
        int id PK
        int event_id FK --> Event
        varchar title
        datetime starts_at
        datetime ends_at
        int capacity        "greater than zero"
        varchar status      "scheduled | open | closed | cancelled"
        datetime created_at
        datetime updated_at
    }

    PARTICIPANT ||--|{ CHECKIN : participant_id
    PARTICIPANT ||--|{ CHECKIN_TOKEN : participant_id
    Participant {
        int id PK
        int user_id FK --> User       "(nullable: synthetic participants)"
        varchar participant_code UNIQUE
        varchar display_name
        datetime created_at
    }

    CHECKIN ||--|{ CHECKIN_TOKEN : NULL "
    Checkin {
        int id PK
        int session_id FK --> Session
        int participant_id FK --> Participant
        int checker_id FK --> User
        datetime checked_in_at UTC
        varchar status          "accepted"
        datetime created_at
        datetime updated_at
    }

    CHECKIN_TOKEN ||--|{ Participant : participant_id "
    CheckinToken {
        int id PK
        int participant_id FK --> Participant
        varchar token_hash        "hashed check-in code"
        datetime expires_at
        datetime revoked_at      (nullable)
        datetime created_at
    }

    AUDIT_ENTRY {
        int id PK
        int actor_user_id FK --> User     (nullable: system actions)
        varchar action                    "checkin_accepted | checkin_rejected"
        varchar target_type               "checkin | token | session"
        int target_id
        varchar result                    "accepted | rejected | failed"
        text old_state                   (JSON, nullable)
        text new_state                   (JSON, nullable)
        varchar reason                   "safe, non-sensitive explanation"
        datetime created_at UTC
    }
}
```

## Table Details

| Table | Key Columns | Constraints |
|---|---|---|
| `User` | `id`, `username` (UNIQUE), `password_hash`, `role`, `is_active` | PK on `id`; UNIQUE on `username` |
| `Event` | `id`, `name`, `venue` (optional), `starts_at`, `ends_at`, `status`, `created_by` | FK → `User.id`; status enum |
| `Session` | `id`, `event_id`, `title`, `starts_at`, `ends_at`, `capacity` (>0), `status` | PK on `id`; FK → `Event.id`; FK → `User.id` (created_by) |
| `Participant` | `id`, `user_id` (nullable), `participant_code` (UNIQUE), `display_name` | PK on `id`; UNIQUE on `participant_code`; FK → `User.id` (user_id) |
| `Checkin` | `id`, `session_id`, `participant_id`, `checked_in_by`, `checked_in_at`, `status` | PK on `id`; UNIQUE on `(session_id, participant_id)`; FK → `Session.id`; FK → `Participant.id`; FK → `User.id` |
| `CheckinToken` | `id`, `participant_id`, `token_hash`, `expires_at`, `revoked_at` | PK on `id`; FK → `Participant.id`; `token_hash` indexed for lookup |
| `AuditEntry` | `id`, `actor_user_id`, `action`, `target_type`, `target_id`, `result`, `old_state`, `new_state`, `reason`, `created_at` | PK on `id`; FK → `User.id` (actor_user_id); result enum |

## Design Decisions

- **Participant.user_id is nullable**: supports synthetic participants (created by organizer without a login account).
- **Checkin.unique constraint on (session_id, participant_id)**: guarantees one accepted check-in per participant per session, even with concurrent submissions.
- **CheckinToken.token_hash is hashed**: uses Werkzeug `generate_password_hash` so raw codes are never stored.
- **AuditEntry stores old_state/new_state as JSON**: captures state changes without exposing sensitive data.
- **All timestamps are UTC**: internal use; UI formats for local display.