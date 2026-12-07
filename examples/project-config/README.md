# Compile and use a local module

This example compiles a configuration reader independently, then imports it into a small application. Its return value contains the JSON encoding of the `name` member, including quotes for a string. The missing-member case raises a nominal exception defined by the module. The client catches that leaf and checks its original message.

From the repository root:

```sh
mkdir -p .build/project-config
dist/clythc build-module examples/project-config/config --name config -o .build/project-config/config.cmod
dist/clythc build examples/project-config/main.clyth --module config=.build/project-config/config.cmod -o .build/project-config/app
.build/project-config/app
```

A successful run exits with status zero. The module's `sources.txt` establishes the order of its source files. Preserve the adjacent `.licenses.json` files when redistributing the module or executable. The compiler rejects missing bindings and archives built for an incompatible SDK.
