# Pausing GCP to save money

Written 2026-12-18. A plan: nothing here has been run. Every step needs the
owner's yes, and step 5 cannot be undone.

## What it saves

The database `omiryn-postgres` is almost the whole cost: roughly $10 a month at
Google's list prices (Mumbai may differ, the real bill was not seen). Stopping
it still costs about $9, for storage and the idle IP address. Deleting it
leaves small storage costs, likely under $1 a month.

Don't turn billing off for the project: DealDost keeps its data, sign-in and
secrets in it.

## What stops working

Sign-up, chat and admin, until the database is back. The landing page stays up.
The 30-day test and the deploy wait.

## Steps

The database holds about 0.12 GB. Two separate copies are made before anything
is deleted.

1. **Stop new writes.** Make the API private, so nothing changes after the copy:
   `gcloud run services update omiryn --region asia-south1 --ingress internal`.
   To undo: `--ingress all`.
2. **Copy to the Mac.** Export to a new private bucket with
   `gcloud sql export sql`, then download it into `backups/` (git ignores it).
   The database's service account needs write access to that bucket; remove the
   access and the bucket afterwards. No password is needed.
3. **Test the copy.** Restore it into a throwaway Postgres 16 in Docker on the
   Mac. For every table, the row count must match the rows in the export file.
   The app must also start on it.
4. **Owner's check.** Open one old chat on the restored copy with the production
   key. Chats are encrypted, so a copy without `omiryn-encryption-master-key` is
   useless. Keep that secret.
   If step 3 or 4 fails, stop here and make the API public again.
5. **Delete the database, keeping Google's final backup for a year:**
   `gcloud sql instances delete omiryn-postgres --enable-final-backup --final-backup-retention-days=365`.
   This also deletes the 7 daily backups. Check that the final backup is listed.
6. **Clear old server images**, keeping the live one (3.4 GB in all).

Don't touch: the `omiryn_bucket` photos, any secret, Firestore, or anything of
DealDost's.

## Bringing it back

1. Create a Postgres 16 database with the same name, `omiryn-postgres`. Google
   allows reuse at once, and the app's saved address keeps working.
2. Restore the final backup into it. After a year, or if that fails, use the copy
   on the Mac.
3. Make the API public again, check `/health`, sign in and open an old chat.
4. Terraform still lists the old database. Run `terraform plan` and read it
   before any `apply`.

The copy on the Mac holds private user data. FileVault is on; keep it out of
cloud folders, and delete it when it is no longer needed.

## Sources

- Stopped databases still pay for storage and IP:
  https://docs.cloud.google.com/sql/docs/postgres/start-stop-restart-instance
- Delete, name reuse, final backup:
  https://docs.cloud.google.com/sql/docs/postgres/delete-instance
- Export:
  https://docs.cloud.google.com/sql/docs/postgres/import-export/import-export-sql
