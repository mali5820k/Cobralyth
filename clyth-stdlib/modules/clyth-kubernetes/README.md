# clyth-kubernetes

Namespaced Kubernetes operations for nine core, apps and batch resources over HTTPS. Includes pagination, label selection and a Pod watch.

The client uses share-by-default. Two names for an endpoint use the same configuration. Each list call returns its own page with names, JSON objects, the continuation token and the resource version. Pass the token back unchanged with the same selector until it is empty. See [Kubernetes API concepts](https://kubernetes.io/docs/reference/using-api/api-concepts/).

Use `getResource(ns, resource, name)` or `listResources(ns, resource, limit, next, labels)` on a bearer or client certificate endpoint. Supported resources are pods, services, configmaps, deployments, replicasets, statefulsets, daemonsets, jobs and cronjobs. Only the Pod API includes watch support.

On the bearer endpoint use `createResource(ns, resource, json)`, `replaceResource(ns, resource, name, json)`, `patchResource(ns, resource, name, mergePatch)` or `deleteResource(ns, resource, name)`. Read the current object before replacing it and include its metadata.resourceVersion. These calls send real writes. The configmap example creates, updates and deletes `clyth-example` in the supplied namespace. Run it only in a disposable namespace.

The transport requires an IPv4 address, DNS name, port and explicit DER trust anchor. Responses are bounded to 2 MiB. Custom resources, cluster-wide operations, automatic discovery and client-certificate writes are outside this API.

## Install and test

Run from this module directory with the Linux x86-64 v1.1.0 SDK on your PATH. The compiler resolves imports offline.

```sh
clythc build tests/check.clyth -o check
./check
clythc build tests/lifecycle.clyth -o lifecycle
python3 -B tests/lifecycle.py ./lifecycle
clythc build examples/kubeclient/resources.clyth -o resources
```

The lifecycle test uses a disposable loopback HTTPS fixture. It requires Python 3 and the OpenSSL command for test certificates. To list Deployments on a cluster you administer, supply a bearer credential through standard input and adapt the example values.

```sh
./resources api.example.org 6443 ca.der demo 192.0.2.10 deployments 'app=web' < token-file
```

Use `import clyth-kubernetes` in application source. Direct dependencies: clyth-http@1.1.0. The source archive is named `clyth-kubernetes.tar.gz`. For manual builds use the same module names with `build-module --name` and `--module`. The standard library is a compiler target.

## Test a disposable control plane

With the SDK on PATH, point `KUBE_APISERVER` and `ETCD` at local executables. Run `bash tests/run-local.sh .build/control-plane` with a fresh output path. Create `.build` first. The Linux test requires user and network namespaces, iproute2, Python 3 and OpenSSL. It starts an empty API server and etcd with loopback only and no nodes. No existing cluster or kubeconfig is used. It exercises two Pod pages, a Pod watch, Deployment label filters and ConfigMap writes, plus rejected requests and certificate authentication. The tested versions are Kubernetes v1.34.3 and etcd 3.6.6.

## Check a local development archive

```sh
python3 -B build-release.py --cli "$(command -v clythp)" --out .build/local
(cd .build/local && sha256sum --strict -c SHA256SUMS)
```

## Licensing & Implementation Provenance

| File | Description |
|---|---|
| [LICENSE](LICENSE) | MIT license covering original Clyth contributions, adaptations, and modifications. |
| [UPSTREAM_PROVENANCE.md](UPSTREAM_PROVENANCE.md) | Technical provenance, pinned upstream commits, original authors, applicable licenses, adapted components, and Clyth-specific modifications. |
| [ExternalLicenses.json](ExternalLicenses.json) | Canonical machine-readable external licensing records, including applicable license texts and copyright notices. |
| [ExternalLicenses.md](ExternalLicenses.md) | Generated human-readable representation of the external licensing records. |

Applicable upstream license terms and copyright notices remain in effect for their respective components. Retain original notices and the generated `.licenses.json` when redistributing compiled modules or applications. Run `python3 scripts/render-licenses.py --check` to verify the local inventory.


### Upstream Acknowledgment & Maintenance Responsibility

Clyth gratefully acknowledges the original developers, maintainers, and contributors whose open-source implementations have contributed to the development of its compiler, standard library, and package ecosystem.

Where an upstream implementation has been ported, translated, or adapted into Clyth, the resulting implementation is independently developed and maintained by the Clyth project. These adaptations are not official upstream releases and do not imply endorsement, affiliation, or maintenance responsibility on the part of the original developers.

Bug reports, feature requests, performance concerns, and support requests specific to Clyth implementations should be directed to the respective Clyth repository rather than to the original upstream maintainers.

All applicable upstream copyrights, licensing terms, and implementation provenance are preserved and acknowledged.
