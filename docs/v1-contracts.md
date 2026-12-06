# v1.0 API contracts

Backend work in progress. Frontend can build against these shapes.

## Auth additions

`User` gains: `email_verified: boolean`, `role: "learner" | "admin"`.

```
POST   /api/auth/verify/request   (auth)                  -> {sent: true, dev_token?: string}
POST   /api/auth/verify           {token}                 -> {user}
POST   /api/auth/forgot           {email}                 -> {sent: true}
POST   /api/auth/reset            {token, password}       -> {ok: true}
GET    /api/auth/sessions         (auth)                  -> {sessions: [{created_at, expires_at, current}]}
DELETE /api/auth/sessions         (auth, ?keep_current=1) -> {revoked: number}
POST   /api/auth/change-password  {current_password, new_password} -> {ok: true}
```

Errors: 400 invalid input/token, 401 bad credentials, 409 email taken, 429 rate limited.

## Admin content

Admin role required (403 otherwise).

```
GET    /api/admin/lessons                 -> {lessons: LessonAdmin[]}
POST   /api/admin/lessons    {lesson}     -> {lesson: LessonAdmin}
PUT    /api/admin/lessons/{id} {lesson}   -> {lesson: LessonAdmin}
POST   /api/admin/lessons/{id}/publish {published: boolean} -> {lesson: LessonAdmin}
DELETE /api/admin/lessons/{id}            -> {ok: true}   // drafts only, 409 if published
```

```ts
type LessonAdmin = {
  id: string;
  track: "kaoyan" | "workplace" | "travel" | "daily";
  title: string;
  subtitle: string;
  cefr: string;
  minutes: number;
  sort: number;
  status: "draft" | "published";
  objectives: string[];
  activities: Activity[];
};
```

Activity types: `choice {prompt, options[], answer: number, explain}`,
`fill {prompt, answer: string[], explain}`, `order {prompt, items[], answer: string[], explain}`,
`retell {prompt, keywords[], min_hits, explain}`.

## Tutor

`POST /api/tutor/turn` response gains `source: "llm" | "script"`.

## Health

`GET /api/health` gains `db: "sqlite" | "postgresql"`.
