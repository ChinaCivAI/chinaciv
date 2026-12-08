import test from "node:test";
import assert from "node:assert/strict";
import { cityShareUrl } from "./share.js";

const https = { origin: "https://civchina.vercel.app", protocol: "https:" };

test("a city with a 6-digit code shares its own page", () => {
  assert.equal(cityShareUrl({ code: "370800" }, https), "https://civchina.vercel.app/c/370800/");
  assert.equal(cityShareUrl({ code: "310000" }, { origin: "http://localhost:8765", protocol: "http:" }), "http://localhost:8765/c/310000/");
});

test("no city, no 6-digit code or a non-web page keeps the current address (null)", () => {
  assert.equal(cityShareUrl(null, https), null);
  assert.equal(cityShareUrl({ code: null }, https), null);
  assert.equal(cityShareUrl({ code: "37080" }, https), null);
  assert.equal(cityShareUrl({ code: "37080a" }, https), null);
  assert.equal(cityShareUrl({ code: "370800" }, { origin: "null", protocol: "file:" }), null);
  assert.equal(cityShareUrl({ code: "370800" }, null), null);
});
