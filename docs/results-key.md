# The results keypair

Every encrypted artifact this repo uploads (`results-<persona>`, `build-log-android`,
`build-log-ios`, `tsc`) is encrypted to one RSA public key. Losing the private half makes
every artifact already uploaded permanently unreadable. Nothing here is secret; the
private half must never be committed to this repo.

## Which key

| | |
| --- | --- |
| Public half (committed) | `results_public.pem`, sha256 `e13f62a2a36eddac886302aa352f4602bfe72ba93470ee69c7cad2d712c381dc` |
| Created | 2026-12-10 |
| Encrypts | `results-<persona>`, `build-log-android`, `build-log-ios`, `tsc` |

## Where the private half lives

1. Vault entry **"MealMind tester results key (private)"** (login kind, value in the
   password field, agent entry, not tied to any website). Created 2026-12-11. This is the
   copy that survives a workspace reset. Reading it into a sandbox needs the owner's
   approval in the vault.
2. A working copy at `/home/sandbox/.mobile-agent-testers/git-fz_mealmind-testers.pem`
   in the agent workspace. Convenient, not durable: the workspace can be reset.

## Recovery

Fetch the vault copy into a private file, then unwrap one artifact:

    openssl pkeyutl -decrypt -inkey <private.pem> -in <name>.key.bin \
      -pkeyopt rsa_padding_mode:oaep -out key.txt
    openssl enc -d -aes-256-cbc -pbkdf2 -salt -in <name>.tgz.enc -out <name>.tgz -pass file:key.txt
    tar xzf <name>.tgz

The artifact zip holds `<name>.key.bin` (the AES key wrapped to the public key) and
`<name>.tgz.enc`. Both are needed. Delete `key.txt` when done.

## If the keypair is ever replaced

Old artifacts stay readable only with the old private half, so keep it (vault entry and
all) when rotating. Replacing `results_public.pem` without keeping the old private key
strands everything uploaded before the change.
