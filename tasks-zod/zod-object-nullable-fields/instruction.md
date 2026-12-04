# Add `ZodObject.nullableFields()` to make every (or selected) object property nullable

## Context

Users who model database rows or API payloads often need an object schema where most or all fields may be `null`. Today they must call `.nullable()` on each property by hand, even though `.partial()` and `.required()` already offer the equivalent bulk operation for optionality (GitHub issue #2893). This adds a `.nullableFields()` method on object schemas that wraps every shape property, or a masked subset, in `ZodNullable`, with full type inference.

## Requirements

R1. `schema.nullableFields()` called with no argument returns a NEW `ZodObject` in which every own key of the original shape is replaced by a `ZodNullable` wrapping the original property schema. For each key `k`, `result.shape[k]` is an instance of `z.ZodNullable` and `result.shape[k].unwrap()` returns the original `schema.shape[k]` by identity. Each wrapped property accepts `null` (output `null`) and everything the original property accepted. A property that is already nullable is still wrapped again; it behaves the same. The original schema is not modified: it still rejects `null` for its fields.
R2. `schema.nullableFields(mask)` accepts a mask object of the same form as `.partial(mask)` / `.required(mask)`. Only keys whose mask value is truthy are wrapped; all other keys keep their original schema by identity. A mask key that is not in the shape throws an `Error` with the message `Unrecognized key: "<key>"`. For example, a mask key `foo` gives `Unrecognized key: "foo"`.
R3. Calling `.nullableFields()` with or without a mask on an object schema that has refinements or checks (non-empty `def.checks`, e.g. after `.refine(...)` or `.superRefine(...)`) throws an `Error` with the exact message `.nullableFields() cannot be used on object schemas containing refinements`. The resulting schema has no checks.
R4. The object's unknown-key configuration is preserved. A strict object still reports `unrecognized_keys` for extra keys. A loose object still passes extra keys through. An object with `.catchall(s)` still validates extra keys against `s`, and `s` itself is not made nullable. A default (strip) object still strips extra keys. Optionality is preserved as well: a property that was optional, e.g. `z.string().optional()`, stays omittable after wrapping, and its key may be absent, `undefined`, or `null`. A property that was required stays required: an absent key still produces an issue.
R5. The result composes with existing object methods. `.nullableFields().partial()` makes every key both optional and nullable, so `{}` and `{ a: null }` both parse. `.nullableFields().required()` still accepts `null` for each key but rejects absent keys. `.pick()`, `.omit()` and `.keyof()` on the result operate on the same keys as the original. `.extend({...})` on the result adds the new keys unwrapped, so they are not nullable. `.partial().nullableFields()` is equivalent in accepted inputs to `.nullableFields().partial()`.
R6. Static types are updated to match. For `const S = z.object({ a: z.string(), b: z.number().optional() }).nullableFields()`, `z.infer<typeof S>` is `{ a: string | null; b?: number | null | undefined }`, and `z.input<typeof S>` has the same shape. With a mask such as `{ a: true }`, only `a` gains `| null`. The object's config type parameter (strip/strict/loose/catchall) is carried over unchanged.

## Interface

New method on the classic `ZodObject` (available from `import { z } from "zod"` and `"zod/v4"`), with overloads mirroring `.partial()`:

```ts
interface ZodObject<Shape, Config> {
  nullableFields(): ZodObject<{ -readonly [k in keyof Shape]: ZodNullable<Shape[k]> }, Config>;
  nullableFields<M extends util.Mask<keyof Shape>>(
    mask: M & Record<Exclude<keyof M, keyof Shape>, never>
  ): ZodObject<{ -readonly [k in keyof Shape]: k extends keyof M ? ZodNullable<Shape[k]> : Shape[k] }, Config>;
}
```

`mask` is optional. Its truthy values select the keys to wrap.

## Examples (normative)

```ts
const User = z.object({ name: z.string(), age: z.number(), nick: z.string().optional() });
const N = User.nullableFields();
N.parse({ name: null, age: null, nick: null }); // => { name: null, age: null, nick: null }
N.parse({ name: "a", age: 1 });                 // => { name: "a", age: 1 }
N.safeParse({ name: null }).success;           // false (age is still required)
User.safeParse({ name: null, age: 1 }).success; // false (original unchanged)
N.shape.name instanceof z.ZodNullable;          // true
N.shape.name.unwrap() === User.shape.name;      // true

const M = User.nullableFields({ name: true });
M.parse({ name: null, age: 1 });               // ok
M.safeParse({ name: "a", age: null }).success; // false
M.shape.age === User.shape.age;                // true

User.nullableFields({ foo: true } as any); // throws Error: Unrecognized key: "foo"
User.refine(() => true).nullableFields();   // throws Error: .nullableFields() cannot be used on object schemas containing refinements

z.strictObject({ a: z.string() }).nullableFields().safeParse({ a: null, x: 1 }); // fails with code "unrecognized_keys"
z.object({ a: z.string() }).catchall(z.number()).nullableFields().safeParse({ a: null, x: null }).success; // false

User.nullableFields().partial().parse({});                  // => {}
User.nullableFields().required().parse({ name: null, age: null, nick: null }); // ok
User.nullableFields().extend({ z: z.string() }).safeParse({ name: null, age: null, z: null }).success; // false

type T = z.infer<typeof N>; // { name: string | null; age: number | null; nick?: string | null | undefined }
```

## Out of scope

No recursive or deep behavior: nested objects, arrays, tuples, records and unions inside properties are not themselves made nullable. The catchall schema is not wrapped. No equivalent is added to `zod/mini` or as a standalone functional helper. No `nullish`/`nonNullable` bulk variants are added. Existing behavior of `.nullable()`, `.partial()`, `.required()`, `.pick()`, `.omit()`, `.extend()`, JSON Schema generation and error messages is unchanged.

## Graded files

Only your changes to non-test files under `packages/zod/src` are graded. Changes anywhere else (configuration, dependencies, build files, existing tests) are not graded, so the feature must not rely on them and must not add dependencies.
