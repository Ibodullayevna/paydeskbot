import { expect, test } from "vitest";
import { compact, day, digits, isNegative, isPositive, onlyDigits, percent, periodLabel, uzs } from "./format";

const plain = (text: string) => text.replaceAll("\u00a0", " ");

test("money is grouped without floating point", () => {
  expect(plain(uzs("4320000.00"))).toBe("4 320 000 UZS");
  expect(plain(digits("999999999999999999.00"))).toBe("999 999 999 999 999 999");
  expect(plain(digits("-500000.00"))).toBe("\u2212500 000");
  expect(digits("-0.00")).toBe("0");
  expect(plain(digits("1000.50"))).toBe("1 000,50");
});

test("signs", () => {
  expect([isPositive("0.00"), isPositive("5.00"), isPositive("-5.00")]).toEqual([false, true, false]);
  expect([isNegative("-0.00"), isNegative("-1.00")]).toEqual([false, true]);
});

test("labels", () => {
  expect(plain(compact(7200000))).toBe("7,2 mln");
  expect(plain(compact(-12000000))).toBe("\u221212 mln");
  expect(compact(0)).toBe("0");
  expect(percent("60.00")).toBe("60%");
  expect(percent("12.50")).toBe("12,5%");
  expect(day("2001-12-25")).toBe("25-dekabr 2001");
  expect(periodLabel("2026-03-01", "month")).toBe("mar 26");
});

test("amount input keeps digits only", () => {
  expect(onlyDigits("0010 000 so'm")).toBe("10000");
  expect(onlyDigits("abc")).toBe("");
});
