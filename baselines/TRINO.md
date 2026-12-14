# Running the P01 `MATCH_RECOGNIZE` baseline

## Setup (macOS, Trino 484)

```sh
brew install trino          # also installs Java 25
D=$(mktemp -d); mkdir -p $D/etc/catalog $D/data
echo 'connector.name=memory' > $D/etc/catalog/memory.properties
printf 'coordinator=true\nnode-scheduler.include-coordinator=true\nhttp-server.http.port=8089\ndiscovery.uri=http://127.0.0.1:8089\n' > $D/etc/config.properties
printf 'node.environment=local\nnode.data-dir=%s/data\nnode.bind-ip=127.0.0.1\nnode.internal-address=127.0.0.1\n' $D > $D/etc/node.properties
sed -e 's/^-XX:InitialRAMPercentage=80$/-Xms1G/' -e 's/^-XX:MaxRAMPercentage=80$/-Xmx4G/' \
    "$(brew --prefix trino)/libexec/etc/jvm.config" > $D/etc/jvm.config
"$(brew --prefix trino)/bin/trino-server" run --etc-dir=$D/etc   # leave running
```

Then, in another terminal: `python3 baselines/run_p01_trino.py`.

## Result

| Case | PitchQL | pandas | MATCH_RECOGNIZE |
|---|---|---|---|
| 6 StatsBomb matches, each team as US (12 runs) | 0 | 0 | 0 |
| Made-up match that should match | 1 | 1 | 1 |
| Regain 8.1 s after the back-pass | 0 | 0 | 0 |
| Our press between their two build-up passes | 1 | 1 | 0 |

The last row is a real miss: `b{2,}` needs the build-up passes in back-to-back rows.
A more complicated pattern might fix it; this has not been tried.

Zero against zero on real matches says little about correctness. Only P01 has been run.
