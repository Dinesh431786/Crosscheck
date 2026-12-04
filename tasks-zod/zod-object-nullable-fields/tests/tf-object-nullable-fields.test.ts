import { expect, expectTypeOf, test } from "vitest";
import * as z from "zod/v4";

function expectError(action: () => unknown, message: string) {
  let thrown: unknown;
  try {
    action();
  } catch (error) {
    thrown = error;
  }
  expect(thrown).toBeInstanceOf(Error);
  expect(thrown).toHaveProperty("message", message);
}

/** "returns a NEW ZodObject in which every own key of the original shape is replaced by a ZodNullable wrapping the original property schema" */
test("test_r1_wraps_all_fields_without_mutating_the_original", () => {
  const original = { a: z.string().min(2), b: z.number(), c: z.boolean().nullable() };
  const schema = z.object(original);
  const result = schema.nullableFields();

  expect(result).toBeInstanceOf(z.ZodObject);
  expect(result).not.toBe(schema);
  for (const key of ["a", "b", "c"] as const) {
    expect(result.shape[key]).toBeInstanceOf(z.ZodNullable);
    expect(result.shape[key].unwrap()).toBe(original[key]);
    expect(result.shape[key].unwrap()).toBe(schema.shape[key]);
    expect(schema.shape[key]).toBe(original[key]);
  }

  const allNull = { a: null, b: null, c: null };
  expect(result.parse(allNull)).toEqual(allNull);
  const nonNull = { a: "ab", b: 42, c: false };
  expect(result.parse(nonNull)).toEqual(nonNull);
  expect(result.safeParse({ ...nonNull, a: "x" }).success).toBe(false);
  expect(schema.safeParse({ ...nonNull, a: null }).success).toBe(false);
  expect(schema.safeParse({ ...nonNull, b: null }).success).toBe(false);
  expect(schema.parse({ ...nonNull, c: null })).toEqual({ ...nonNull, c: null });
});

/** "every own key of the original shape is replaced by a ZodNullable wrapping the original property schema" */
test("test_r1_wraps_the_property_without_changing_nested_fields", () => {
  const child = z.object({ value: z.string() });
  const result = z.object({ child }).nullableFields();
  expect(result.shape.child.unwrap()).toBe(child);
  expect(result.parse({ child: null })).toEqual({ child: null });
  expect(result.parse({ child: { value: "ok" } })).toEqual({ child: { value: "ok" } });
  expect(result.safeParse({ child: { value: null } }).success).toBe(false);
});

/** "Only keys whose mask value is truthy are wrapped; all other keys keep their original schema by identity." */
test("test_r2_selects_truthy_mask_keys_and_preserves_the_rest", () => {
  const schema = z.object({ a: z.string(), b: z.number(), c: z.boolean() });
  const result = schema.nullableFields({ a: true, b: false } as any);
  expect(result.shape.a).toBeInstanceOf(z.ZodNullable);
  expect(result.shape.a.unwrap()).toBe(schema.shape.a);
  expect(result.shape.b).toBe(schema.shape.b);
  expect(result.shape.c).toBe(schema.shape.c);
  const valid = { a: null, b: 1, c: true };
  expect(result.parse(valid)).toEqual(valid);
  expect(result.safeParse({ ...valid, b: null }).success).toBe(false);
  expect(result.safeParse({ ...valid, c: null }).success).toBe(false);

  const emptyMask = schema.nullableFields({});
  expect(emptyMask.shape.a).toBe(schema.shape.a);
  expect(emptyMask.shape.b).toBe(schema.shape.b);
  expect(emptyMask.shape.c).toBe(schema.shape.c);
});

/** "A mask key that is not in the shape throws an Error with the message `Unrecognized key: \"<key>\"`." */
test.each([true, false])("test_r2_rejects_unknown_mask_key_even_when_its_value_is_%s", (value) => {
  const schema = z.object({ a: z.string() });
  expectError(() => schema.nullableFields({ foo: value } as any), 'Unrecognized key: "foo"');
});

/** "Calling `.nullableFields()` with or without a mask on an object schema that has refinements or checks [...] throws an `Error`" */
test.each(["refine", "superRefine"] as const)("test_r3_rejects_%s_with_and_without_mask", (method) => {
  const base = z.object({ a: z.string() });
  const schema = method === "refine" ? base.refine(() => true) : base.superRefine(() => {});
  const message = ".nullableFields() cannot be used on object schemas containing refinements";
  expectError(() => schema.nullableFields(), message);
  expectError(() => schema.nullableFields({ a: true }), message);
});

/** "A strict object still reports `unrecognized_keys` for extra keys." */
test("test_r4_preserves_strict_unknown_key_handling", () => {
  const result = z.strictObject({ a: z.string() }).nullableFields();
  expect(result.parse({ a: null })).toEqual({ a: null });
  const extra = result.safeParse({ a: null, x: 1 });
  expect(extra.success).toBe(false);
  if (!extra.success) {
    expect(extra.error.issues).toContainEqual(expect.objectContaining({ code: "unrecognized_keys" }));
  }
});

/** "A loose object still passes extra keys through." */
test("test_r4_preserves_loose_unknown_key_handling", () => {
  const result = z.looseObject({ a: z.string() }).nullableFields({ a: true });
  const input = { a: null, x: 1, y: null };
  expect(result.parse(input)).toEqual(input);
});

/** "An object with `.catchall(s)` still validates extra keys against `s`, and `s` itself is not made nullable." */
test("test_r4_preserves_catchall_validation", () => {
  const result = z.object({ a: z.string() }).catchall(z.number()).nullableFields();
  expect(result.parse({ a: null, x: 1 })).toEqual({ a: null, x: 1 });
  expect(result.safeParse({ a: null, x: "1" }).success).toBe(false);
  expect(result.safeParse({ a: null, x: null }).success).toBe(false);
});

/** "A default (strip) object still strips extra keys." */
test("test_r4_preserves_default_strip_behavior", () => {
  const result = z.object({ a: z.string() }).nullableFields();
  expect(result.parse({ a: null, x: 1 })).toEqual({ a: null });
});

/** "a property that was optional [...] stays omittable after wrapping, and its key may be absent, `undefined`, or `null`." */
test("test_r4_preserves_optionality_but_still_requires_required_fields", () => {
  const result = z.object({ a: z.string(), b: z.string().optional() }).nullableFields();
  expect(result.parse({ a: null })).toEqual({ a: null });
  expect(result.safeParse({ a: null, b: undefined }).success).toBe(true);
  expect(result.parse({ a: null, b: null })).toEqual({ a: null, b: null });
  const missing = result.safeParse({ b: null });
  expect(missing.success).toBe(false);
  if (!missing.success) {
    expect(missing.error.issues).toContainEqual(expect.objectContaining({ path: ["a"] }));
  }
});

/** "`.nullableFields().partial()` makes every key both optional and nullable, so `{}` and `{ a: null }` both parse." */
test("test_r5_composes_with_partial_in_both_orders", () => {
  const schema = z.object({ a: z.string(), b: z.number().optional() });
  const nullablePartial = schema.nullableFields().partial();
  const partialNullable = schema.partial().nullableFields();
  for (const input of [{}, { a: null }, { b: null }, { a: "ok", b: 2 }, { a: null, b: null }]) {
    expect(nullablePartial.parse(input)).toEqual(input);
    expect(partialNullable.parse(input)).toEqual(input);
  }
  for (const input of [{ a: 2 }, { b: "no" }]) {
    expect(nullablePartial.safeParse(input).success).toBe(false);
    expect(partialNullable.safeParse(input).success).toBe(false);
  }
});

/** "`.nullableFields().required()` still accepts `null` for each key but rejects absent keys." */
test("test_r5_composes_with_required", () => {
  const result = z.object({ a: z.string(), b: z.number().optional() }).nullableFields().required();
  const input = { a: null, b: null };
  expect(result.parse(input)).toEqual(input);
  expect(result.safeParse({ a: null }).success).toBe(false);
  expect(result.safeParse({ b: null }).success).toBe(false);
});

/** "`.pick()`, `.omit()` and `.keyof()` on the result operate on the same keys as the original." */
test("test_r5_composes_with_pick_omit_and_keyof", () => {
  const schema = z.object({ a: z.string(), b: z.number(), c: z.boolean() });
  const result = schema.nullableFields();
  const picked = result.pick({ a: true });
  const omitted = result.omit({ b: true });
  expect(Object.keys(picked.shape).sort()).toEqual(Object.keys(schema.pick({ a: true }).shape).sort());
  expect(Object.keys(omitted.shape).sort()).toEqual(Object.keys(schema.omit({ b: true }).shape).sort());
  expect(picked.parse({ a: null })).toEqual({ a: null });
  expect(omitted.parse({ a: null, c: null })).toEqual({ a: null, c: null });
  const keys = result.keyof();
  for (const key of ["a", "b", "c"]) expect(keys.parse(key)).toBe(key);
  expect(keys.safeParse("x").success).toBe(false);
});

/** "`.extend({...})` on the result adds the new keys unwrapped, so they are not nullable." */
test("test_r5_composes_with_extend", () => {
  const result = z.object({ a: z.string() }).nullableFields().extend({ extra: z.string() });
  expect(result.parse({ a: null, extra: "ok" })).toEqual({ a: null, extra: "ok" });
  expect(result.safeParse({ a: null, extra: null }).success).toBe(false);
});

/** "`z.infer<typeof S>` is `{ a: string | null; b?: number | null | undefined }`, and `z.input<typeof S>` has the same shape." */
test("test_r6_infers_nullable_inputs_and_outputs_for_all_fields", () => {
  const result = z.object({ a: z.string(), b: z.number().optional() }).nullableFields();
  type Expected = { a: string | null; b?: number | null | undefined };
  expectTypeOf<z.infer<typeof result>>().toEqualTypeOf<Expected>();
  expectTypeOf<z.input<typeof result>>().toEqualTypeOf<Expected>();
});

/** "With a mask such as `{ a: true }`, only `a` gains `| null`." */
test("test_r6_infers_nullable_inputs_and_outputs_for_selected_fields", () => {
  const result = z.object({ a: z.string(), b: z.number().optional() }).nullableFields({ a: true });
  type Expected = { a: string | null; b?: number | undefined };
  expectTypeOf<z.infer<typeof result>>().toEqualTypeOf<Expected>();
  expectTypeOf<z.input<typeof result>>().toEqualTypeOf<Expected>();
});

type ObjectConfig<T> = T extends z.ZodObject<infer _Shape, infer Config> ? Config : never;

/** "The object's config type parameter (strip/strict/loose/catchall) is carried over unchanged." */
test("test_r6_preserves_object_config_types", () => {
  const shape = { a: z.string() };
  const strip = z.object(shape);
  const strict = z.strictObject(shape);
  const loose = z.looseObject(shape);
  const catchall = z.object(shape).catchall(z.number());
  const mask = { a: true } as const;
  const stripResult = strip.nullableFields();
  const strictResult = strict.nullableFields(mask);
  const looseResult = loose.nullableFields();
  const catchallResult = catchall.nullableFields(mask);
  expectTypeOf<ObjectConfig<typeof stripResult>>().toEqualTypeOf<ObjectConfig<typeof strip>>();
  expectTypeOf<ObjectConfig<typeof strictResult>>().toEqualTypeOf<ObjectConfig<typeof strict>>();
  expectTypeOf<ObjectConfig<typeof looseResult>>().toEqualTypeOf<ObjectConfig<typeof loose>>();
  expectTypeOf<ObjectConfig<typeof catchallResult>>().toEqualTypeOf<ObjectConfig<typeof catchall>>();
});
