# PaisaFlow finance Function

This is the source for the authenticated finance API described by the Appwrite review files. It is not deployed by this project.

## Security boundary

- Invoke through Appwrite's authenticated Function execution API; do not make this function publicly callable by guest sessions.
- Require both Appwrite's invoking-user ID and JWT headers. Validate the JWT against Appwrite Account before using the user ID.
- Keep the Function's injected `x-appwrite-key` inside this runtime. Give the Function only `rows.read` and `rows.write` scopes.
- Do not log headers, bodies, JWTs, cookies, descriptions, or money values.
- The function rejects unknown input fields. It derives `user_id`, attaches row read/update/delete permission only for the verified user, and checks ownership before get/update/delete.
- The tables must have Row Security enabled and no direct user table permissions.

## Runtime configuration expected after approval

Appwrite supplies `APPWRITE_FUNCTION_PROJECT_ID`, `APPWRITE_FUNCTION_API_ENDPOINT`, the authenticated `x-appwrite-user-id`, `x-appwrite-user-jwt`, and an ephemeral `x-appwrite-key`. Configure `PAISAFLOW_DATABASE_ID` as a Function environment variable. The Function needs its database tables and indexes to exist first.

The Function uses `requests`; see `requirements.txt`. Current expected runtime is Python 3.10 or newer. A live two-user test and a schema compatibility check are required before this code is treated as verified. Do not deploy this folder or apply the schema without explicit approval.
