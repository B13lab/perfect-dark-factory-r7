# Run

From the repository root:

```sh
docker build -t exposure-stage-1 stage-1
docker run --name exposure-stage-1 -e PORT=8080 -p 8080:8080 exposure-stage-1
```

The database is stored in the container writable layer and survives a container restart. Mount `/data` to retain it across container replacement.
