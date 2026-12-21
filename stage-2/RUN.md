# Run

From the repository root:

```sh
docker build -t exposure-stage-2 stage-2
docker run --name exposure-stage-2 -e PORT=8080 -p 8080:8080 exposure-stage-2
```

Visit `http://localhost:8080/dashboard` and enter the operations token. The database is stored in the container writable layer and survives a container restart. Mount `/data` to retain it across container replacement.
