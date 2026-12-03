import { expect, test } from "vitest";

import * as z from "zod/v4";

test("squish trims and collapses whitespace runs", () => {
  expect(z.string().squish().parse("  a   b \n\t c  ")).toBe("a b c");
});

test("squish leaves single spaces alone", () => {
  expect(z.string().squish().parse("a b")).toBe("a b");
});

test("squish runs before later checks", () => {
  expect(z.string().squish().max(3).safeParse("  a   b  ").success).toBe(true);
});
