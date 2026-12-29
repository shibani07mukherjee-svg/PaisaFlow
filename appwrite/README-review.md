# Appwrite setup proposal (review only)

These files describe a proposed Appwrite Cloud TablesDB setup for PaisaFlow. They are review documents, not an Appwrite CLI manifest or executable migration. Nothing here has been applied to an Appwrite project.

## Proposed files

- `schema-review.json` describes the finance tables, columns, indexes, and recurrence uniqueness rule.
- `permissions-review.json` describes the deny-by-default database settings, trusted write path, and isolation tests.

The proposed database ID is `paisaflow-main`. It is only a suggested ID. Creating a database, tables, indexes, or Function requires separate approval.

## Data model

The proposal has five user-owned tables: `expenses` (income and expenses), `monthly_budgets`, `category_budgets`, `recurring_rules`, and `savings_goals`. Each has a `user_id` column with the Appwrite Auth account ID. The column helps the app query the correct owner's rows, but it is not by itself an access rule.

Money is stored as integer paise in 64-bit `bigint` columns. Dates and months use `YYYY-MM-DD` and `YYYY-MM` text formats to match PaisaFlow's current calculations. The app must validate these formats because the text column does not enforce them.

The Appwrite Auth account provides the profile name and email. Profile name changes use the authenticated Account API. Email changes require the appropriate Appwrite verification flow. No separate profile table or password field is proposed.

## Revised write and access path

The earlier proposal allowed every signed-in account to create rows directly. This revision removes all direct table permissions for users. Instead, all finance reads and writes go through one authenticated Appwrite Function.

1. A user signs in with Appwrite Auth.
2. PaisaFlow's server obtains a short-lived JWT for that account and calls the finance Function as that user.
3. The Function validates the JWT with Appwrite Auth and obtains the account ID from the verified identity, not from request data.
4. The Function uses its own narrowly scoped server credential for database operations. It rejects unrecognized operations and fields, derives `user_id` itself, and always filters by the verified account ID.
5. On each created row, the Function assigns read, update, and delete permissions to that same account. Updates cannot alter `user_id` or the row permissions.

Tables have Row Security enabled and no table-level permissions. That blocks direct user access to rows. The Function's credential can bypass Appwrite row permissions, so it must stay inside the Function, have only row read/write scopes, and enforce owner checks on every operation. It must never be placed in a browser, UI, user session, or repository file. Appwrite Functions can receive a JWT for the invoking user, and Appwrite documents that Server SDK API keys bypass normal row permissions. [Function execution](https://appwrite.io/docs/products/functions/execute), [Function request identity headers](https://appwrite.io/docs/products/functions/develop), [JWT guidance](https://appwrite.io/docs/products/auth/jwt)

The Function must return the same not-found response for a missing row and a row owned by someone else. It should validate the owner of recurring rules before generating expenses. No user-supplied `user_id` or `$permissions` field is accepted.

## Pagination and search

Appwrite list calls return a limited page by default. The Function should retrieve a user's records with a stable sort and cursor pagination (`cursorAfter`) until all pages for that user have been read. It must apply the verified `user_id` filter on every page. This lets the dashboard, totals, and CSV export include the user's complete dataset rather than only the first page. [Appwrite row pagination](https://appwrite.io/docs/products/databases/tablesdb/rows)

To preserve PaisaFlow's current search behavior, the Function can apply the existing text/date/category/amount filters to the paginated records belonging to that one user. Search results and CSV export are returned only after owner filtering. If datasets become large, a later review can add a full-text index and server-side search without changing the security boundary.

## Recurrence uniqueness

A generated expense has a recurrence rule ID in `recurrence_id`; an ordinary expense leaves that field empty. A unique index on `(user_id, recurrence_id, date)` allows only one occurrence for a given owner, rule, and scheduled date. The Function must handle a duplicate-key response as an already-created occurrence and advance the rule safely. Before applying, confirm Appwrite's unique-index handling for null values; ordinary expenses have no recurrence ID and must be allowed to share dates.

## Two-user isolation test

Before treating isolation as verified, test with two real test accounts against an approved test project:

- Create data under accounts A and B across all five finance tables.
- Confirm each account's dashboard, transaction search, and CSV export contain only its own rows.
- Using B, request A's row IDs for read, update, and delete. Each must be denied or return not found, and A's data must remain unchanged.
- Submit forged `user_id` and `$permissions` fields as B. The Function must reject or ignore them and create data only for B.
- Attempt direct table access as both users. It must be denied by the tables' empty user permissions.
- Trigger two overlapping generation requests for the same recurring rule/date. Exactly one expense occurrence must remain.

Unit tests can cover Function request validation and mocked ownership rules first. Live two-user tests are still needed later; passing unit tests alone does not prove Appwrite configuration is correct.

## Scope and safety

This proposal does not include a notification table; notifications remain a later phase. It does not migrate SQLite records or change the existing SQLite schema. Supabase files and the current local preview remain separate and untouched. No credentials, Appwrite project, migration command, or deployment are included.

## Source references

- [Appwrite permissions](https://appwrite.io/docs/advanced/security/permissions)
- [TablesDB permissions](https://appwrite.io/docs/products/databases/tablesdb/permissions)
- [Appwrite Functions execution](https://appwrite.io/docs/products/functions/execute)
- [Function request headers](https://appwrite.io/docs/products/functions/develop)
- [Appwrite JWT](https://appwrite.io/docs/products/auth/jwt)
- [TablesDB rows and pagination](https://appwrite.io/docs/products/databases/tablesdb/rows)
- [TablesDB data types and indexes](https://appwrite.io/docs/products/databases/tablesdb/tables)
