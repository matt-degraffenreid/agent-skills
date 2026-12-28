# Before-and-after rewrites and editorial checklist

This reference demonstrates how mechanical rules and editorial judgment work
together across common developer documentation surfaces.

## README quickstart rewrite

<!-- doc-style: disable -->
**Before (avoid):**

```markdown
# Getting Started With Our Awesome CLI!

In order to utilize our tool, simply click [here](https://example.com/install)
to download it! Currently, this will allow you to easily deploy containers in
seconds with 100% secure defaults. Run `mycli init YOUR_PROJECT` e.g. for
staging.
```
<!-- doc-style: enable -->

**After (recommended):**

````markdown
# Get started with the CLI

This quickstart shows you how to install the CLI and initialize a staging
project. Before you begin, install Git 2.40 or later.

1. Download the binary from the
   [CLI installation guide](https://example.com/install).
2. Initialize a staging workspace:

   ```bash
   mycli init PROJECT_NAME
   ```

   Replace *`PROJECT_NAME`* with your target workspace identifier.

The CLI generates a project configuration with TLS enabled by default.
````

## Inclusive and global-ready conceptual prose

<!-- doc-style: disable -->
**Before (avoid):**

> Since the master node can get overloaded, there is a sanity check that kills
> dummy workers and/or fails over to the slave node. This ensures zero downtime
> while older versions used a whitelist.
<!-- doc-style: enable -->

**After (recommended):**

> Because the primary node can reach capacity, a health check terminates idle
> placeholder workers, fails over to a replica node, or performs both actions.
> This failover flow reduces downtime. Earlier versions relied on an allowlist
> instead of dynamic health checks.

## Procedural UI instructions

<!-- doc-style: disable -->
**Before (avoid):**

> ## Configuring Alerts
> ### Creating a Policy
>
> To configure alerts:
> - Click on the "Alerts" tab, check the "Email" checkbox, and press the "Save"
>   button if you want email notifications!
>
> ![screenshot](https://example.com/images/alerts.png)
<!-- doc-style: enable -->

**After (recommended):**

> ## Configure alerts
>
> Create alert policies to route operational events to your team's notification
> channels.
>
> ### Create a policy
>
> To receive email notifications for alert events, follow these steps:
>
> 1. Select the **Alerts** tab.
> 2. Select the **Email** checkbox.
> 3. Click **Save**.
>
> ![Alert policy dialog showing the Email checkbox selected and Save button highlighted](https://example.com/images/alerts.png)

## API reference docstrings

<!-- doc-style: disable -->
**Before (avoid):**

```python
class TokenBucket:
    """TokenBucket is a class that will throttle e.g. API requests.

    This class handles rate limiting for your service.
    """

    def consume(self, tokens: int, dry_run: bool = False) -> bool:
        """Consume tokens from the bucket.

        Args:
            tokens: number of tokens
            dry_run: whether dry run is true
        Returns:
            boolean indicating success
        """
```
<!-- doc-style: enable -->

**After (recommended):**

```python
class TokenBucket:
    """Enforces burst-tolerant rate limits using a refillable token pool.

    Instantiate one bucket per tenant or endpoint and call `consume()` before
    forwarding each request.
    """

    def consume(self, tokens: int, dry_run: bool = False) -> bool:
        """Deducts tokens from the bucket when sufficient capacity exists.

        Args:
            tokens: The number of tokens to reserve. Must be positive.
            dry_run: If true, checks capacity without deducting tokens. If
                false, deducts tokens immediately. *Default:* false.

        Returns:
            True if the bucket has enough tokens; false otherwise.

        Raises:
            ValueError: If `tokens` is less than or equal to zero.
        """
```

## CLI documentation and sample code

<!-- doc-style: disable -->
**Before (avoid):**

````markdown
Run the command below to sync foo to your bucket:

```
$ syncctl push [--region=us-east1 | --global] MY_BUCKET foo/bar.txt
```

```python
# call connect
client = connect(api_key="YOUR_API_KEY")
...
client.upload("foo.txt")
```
````
<!-- doc-style: enable -->

**After (recommended):**

````markdown
To upload a local file to a regional bucket, run the
[`syncctl push`](https://example.com/docs/syncctl-push) command:

```bash
syncctl push \
    --region=REGION \
    BUCKET_NAME \
    LOCAL_FILE_PATH
```

Replace the following values:

- *`REGION`*: The deployment region, such as `us-central1`.
- *`BUCKET_NAME`*: The destination storage bucket name.
- *`LOCAL_FILE_PATH`*: The path to the local file to upload.

The following example uploads a report while keeping credentials out of source
code:

```python
import os
from syncsdk import Client

# Read credentials from the environment so secrets stay out of version control.
client = Client(api_key=os.environ["SYNC_API_KEY"])
client.upload(bucket="reports-archive", source_path="daily_report.csv")
```

**Anti-example (do not hardcode secrets):**

```python
# Avoid embedding credentials directly in application code.
client = Client(api_key="example-hardcoded-key-do-not-copy")
```
````

## Human editorial review checklist

Run the mechanical gate first, then verify these editorial checks that automated
linters cannot prove:

1. **Scope and audience:** Does the opening declare target audience, scope,
   non-scope, and prerequisites?
2. **Actor clarity:** Does every sentence make clear whether the reader, the
   CLI, the server, or an external client performs the action?
3. **Condition placement:** Do conditions and prerequisites appear before the
   instructions that depend on them?
4. **Terminology and pronouns:** Is every domain term used consistently, every
   acronym justified, and every pronoun unambiguous?
5. **List and table craft:** Are list items grammatically parallel, tables
   reserved for multi-attribute data, and headings task-oriented?
6. **Code and diagram pedagogy:** Is every command click-to-copy runnable, every
   comment explaining *why*, every risky API paired with an anti-example, and
   every diagram focused on one caption-first takeaway?
7. **Brownfield discipline:** On existing documents, are edits scoped cleanly to
   touched sections without gratuitous churn across unrelated legacy prose?
