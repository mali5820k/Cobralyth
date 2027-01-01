# clyth-math

Choose binary64 for a wider range or Q16.16 for fixed-point coordinates.

## Binary64

Run `clyth build examples/precision.clyth -o precision` and `./precision`. The square root of two, slope of x² at three and integral over [0, 1] print as `1.414213562373095`, `6.00` and `0.333333333333333`.

Use `f64Ratio(1, 10)` for one tenth. Pass the result to `f64Add`, `f64Sub`, `f64Mul`, `f64Div` and `f64Sqrt`. Print with `f64Text(value, 6)`. The uint64 holds the IEEE 754 bits. Ordinary operators would do integer arithmetic on those bits. The software routines round to nearest with ties to even, support subnormals and infinities, and canonicalize NaNs. They expose neither floating-point status flags nor alternate rounding modes.

## Fixed point

Use fixed-point numbers to sample a function, solve a small linear system or step a simulation. Each value is an int32 measured in units of 1/65536. Use `mathInt(3)` for three, `mathRatio(1, 4)` for a quarter and `mathText(x, 3)` to print three decimal places. The raw integer 3 means three **units** of 1/65536.

## Differentiate and integrate

With the complete Clyth 1.1.0 SDK on PATH, build from this directory offline.

```sh
clyth build examples/calculus.clyth -o calculus
./calculus
```

~~~clyth
import clyth-math
int32 square(int32 x) { return mathMul(x,x); }
int32 main() {
    int32 slope=mathDerivative(square,mathInt(3),mathRatio(1,16));
    int32 area=mathIntegral(square,0,mathOne(),64);
    emitText("Slope at 3: "+mathText(slope,2)+"\n");
    emitText("Area from 0 to 1: "+mathText(area,4)+"\n");
    return 0;
}
~~~

The function is x squared. Its slope at three is six and its integral between zero and one is one third.

```text
Slope at 3: 6.00
Area from 0 to 1: 0.3333
```

## API and limits

- `mathAdd`, `mathSub`, `mathMul` and `mathDiv` check the result. Use them in place of raw multiplication and division, which have the wrong scale. Inputs and results range from −2147483647 to 2147483647 raw. Range and domain errors raise MathError.
- `mathOne()`, `mathPi()`, `mathSin`, `mathCos`, `mathTan`, `mathSqrt`, `mathExp` and `mathLog` use radians, the natural exponential and the natural logarithm.
- `mathMean(xs)`, `mathVariance(xs, sample)` and `mathDot(xs, ys)` read vectors of fixed-point values. Set sample to true for division by n − 1.
- `mathSolve(matrix, rhs)` takes a square matrix in row order, solves on copies with partial pivoting and returns a new vector. A zero pivot raises MathError.Singular.
- `mathDerivative(f, x, h)` needs a positive step. `mathIntegral(f, a, b, steps)` needs an even interval count between 2 and 8192. `mathRk4Step(slope, x, y, h)` returns the next y for a scalar equation. Each operation can round, including intermediate products. Avoid poorly conditioned systems and steps smaller than one unit. These routines do not estimate error.

## Tests

```sh
clyth build tests/check.clyth -o check && ./check
clyth build tests/reference.clyth -o reference
git clone https://github.com/PetteriAimonen/libfixmath.git libfixmath
git -C libfixmath checkout --detach eb9220c57e477e822357e28f86c909f381a5e751
python3 -B tests/reference.py libfixmath ./reference
```

The optional comparison uses Python, Git and a C compiler. It checks five functions on a deterministic sample. Applications need none of these reference files.

## Check a local development archive

```sh
python3 -B scripts/render-licenses.py --check
python3 -B build-release.py --cli "$(command -v clythp)" --out build-v1.1.0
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
