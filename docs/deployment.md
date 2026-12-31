# Put it online

There are two ways:

- **Only the demo page, free.** See [the last section](#only-the-demo-page). Nothing can be uploaded there.
- **The whole app on a server.** This is what the rest of this page describes.

This sets up one server with HTTPS and a login. The login is one password for one owner. Visitors without it
see only the start page with its demo, and the scoreboard.

It has been run end to end with a certificate for `localhost`. It has not yet run on a public address.

```mermaid
flowchart LR
    U[Browser] -->|HTTPS| C[Caddy]
    C -->|/api| A[API]
    C -->|everything else| W[Web app]
    A --> D[(PostgreSQL)]
    A --> R[(Redis<br/>jobs, logins, limits)]
    R --> K[Worker]
    K --> D
    A --> S[(Uploads volume<br/>or S3 bucket)]
    K --> S
```

Only Caddy can be reached from outside.

## You need

- A Linux server with [Docker](https://docs.docker.com/engine/install/) and Compose 2.24 or later. Plan for
  4 GB of memory, 2 processor cores and 15 GB of disk. All services together used about 1.4 GB while analysing a
  20-second video; longer ones need more.
- A domain name whose DNS record points to the server.
- Ports 80 and 443 open. Caddy needs both to get its certificate.

## Start it

On the server:

```bash
git clone https://github.com/Eahiya/viral-or-dead.git && cd viral-or-dead
```

```bash
cp .env.example .env && chmod 600 .env
```

Set these in `.env`:

| Variable | Value |
|---|---|
| `SITE_ADDRESS` | Your domain, such as `reels.example.com` |
| `APP_PASSWORD` | The password you will log in with, at least 12 characters |
| `POSTGRES_PASSWORD` | A new password of letters and digits. You never type it again |

This makes a random password. Run it once for each of the two:

```bash
openssl rand -hex 24
```

Then start everything. It stops with a message if one of the three is missing.

```bash
docker compose -f docker-compose.yml -f docker-compose.prod.yml up -d --build --wait
```

Open `https://` and your domain. Always name both files: `docker compose up` alone starts the local version,
which has no login and listens only on the server itself.

If you ran the local version on this server before, its database keeps the old password and the API cannot
connect. Change it inside PostgreSQL, or start with an empty database.

## Keep videos in a bucket

By default videos stay in a Docker volume on the server. To keep them in S3, Cloudflare R2, MinIO or another
S3-compatible service, make a **private** bucket and set these before you start:

| Variable | Value |
|---|---|
| `S3_BUCKET` | The name of the bucket |
| `S3_ENDPOINT_URL` | The address of the service. Leave it empty for Amazon S3 |
| `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY` | A key that can read, write, list and delete in this bucket only |
| `AWS_DEFAULT_REGION` | The region of the bucket |

The browser gets a link to each video that works for one hour. Videos are not moved when you switch, so
decide before the first upload. If the bucket keeps old versions, a deleted video stays there until the
bucket removes it.

## Limits

| What | Limit |
|---|---|
| Login attempts | 10 in 15 minutes from one address |
| Public pages | 120 requests a minute from one address |
| Uploads, retries, searches for fixes, new cuts, calibrations | 20 an hour each |

Every search for fixes costs money if you add an Anthropic key. Set a spending limit in the Anthropic
console as well.

## Look after it

- **Update:** `git pull`, then the start command again.
- **Log out everywhere:** change `APP_PASSWORD` and run the start command again.
- **See what went wrong:** log in and open System status, or read the logs:

```bash
docker compose -f docker-compose.yml -f docker-compose.prod.yml logs --tail 100 api worker caddy
```

- **Back up the database** (videos in the volume need their own backup):

```bash
docker compose -f docker-compose.yml -f docker-compose.prod.yml exec -T db sh -c 'pg_dump -U "$POSTGRES_USER" "$POSTGRES_DB"' > backup.sql
```

## Only the demo page

The start page with its demo report needs no API, so any host for Next.js can serve it. On Vercel, import the
repository with these settings:

| Setting | Value |
|---|---|
| Root directory | `apps/web` |
| Environment variable | `NEXT_PUBLIC_DEMO_ONLY` = `1` |

The upload area is replaced by a link to this repository, and all other pages lead back to the start page.
https://viral-or-dead.vercel.app runs this way and is built again after every push to `main`.
