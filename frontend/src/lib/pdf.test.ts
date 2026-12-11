import { describe, expect, it } from "vitest";
import { NOT_STORED, pdfHref, SAMPLE_PDF_URL } from "./pdf";

const RUN = "a".repeat(64);
const OTHER = "b".repeat(64);

describe("pdfHref", () => {
  it("opens the uploaded file when its hash matches the run", () => {
    expect(pdfHref(19, RUN, { uploaded: { url: "blob:x", sha256: RUN }, sampleSha256: OTHER })).toEqual({ href: "blob:x#page=19", note: null });
  });

  it("opens the DemoSure PDF only when the run's hash matches it", () => {
    expect(pdfHref(3, RUN, { uploaded: null, sampleSha256: RUN })).toEqual({ href: `${SAMPLE_PDF_URL}#page=3`, note: null });
  });

  it("gives no link when neither hash matches, even for a seeded run, and says the PDF isn't stored", () => {
    expect(pdfHref(3, RUN, { uploaded: { url: "blob:x", sha256: OTHER }, sampleSha256: OTHER }))
      .toEqual({ href: null, note: NOT_STORED });
  });

  it("gives no link and no note for an old recording or fixture without a hash", () => {
    expect(pdfHref(3, undefined, { uploaded: { url: "blob:x", sha256: RUN }, sampleSha256: RUN }))
      .toEqual({ href: null, note: null });
  });
});
