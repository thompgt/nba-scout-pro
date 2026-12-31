import assert from "node:assert/strict";
import { test } from "node:test";
import { unsupportedNumbers } from "./report-check.ts";

const data = "2026-27: 28.2 PTS, TS% 61.27, impact -4.6, Scoring 99, 10 games, 36 minutes";

test("numbers from the data pass, also when rounded or negative", () => {
  assert.deepEqual(unsupportedNumbers("Scores 28.2 (99th percentile) on 61.3% or 61% shooting, rated -4.6.", data), []);
});

test("invented numbers are listed once", () => {
  assert.deepEqual(unsupportedNumbers("He hits 44.1% of threes, yes 44.1%, and 31 a night.", data), ["44.1%", "31"]);
  assert.deepEqual(unsupportedNumbers("At 28.3 points and in the 98th percentile", data), ["28.3", "98"]);
  assert.deepEqual(unsupportedNumbers("Takes 3% of shots there", data), ["3%"]);
});

test("basketball terms, seasons and small counts are not statistics", () => {
  assert.deepEqual(unsupportedNumbers("In 2026-27 a 3-and-D wing, good 1-on-1, a 7-foot 5-man in the top 5.", data), []);
});

test("numbers written as words cannot slip past the check", () => {
  assert.deepEqual(unsupportedNumbers("A ninety-four percentile rate and one hundred for scoring over ten games.", data), ["ninety-four", "one hundred"]);
});
