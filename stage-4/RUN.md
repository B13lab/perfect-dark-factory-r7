# Run

From the repository root:

```sh
docker build -t exposure-stage-4 stage-4
docker run --name exposure-stage-4 -e PORT=8080 -p 8080:8080 exposure-stage-4
```

Visit `http://localhost:8080/dashboard` and enter the operations token. The database is stored in the container writable layer and survives a container restart. Mount `/data` to retain it across container replacement.
