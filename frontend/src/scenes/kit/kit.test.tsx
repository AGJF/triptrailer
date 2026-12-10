import { render } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { Background } from "./backgrounds";
import { Traveller } from "./characters";
import { backgroundKind, PROP_IDS, poseFor } from "./ids";
import { Prop } from "./props";

describe("scene kit fallbacks", () => {
  it("maps every Director background id, and an unknown one falls back to the city", () => {
    expect(["city", "airport", "ski_slope", "beach"].map(backgroundKind)).toEqual(Array(4).fill("outdoor"));
    expect(["indoor", "hospital", "hotel"].map(backgroundKind)).toEqual(Array(3).fill("indoor"));
    expect(backgroundKind("volcano")).toBe("outdoor");
  });

  it("maps worried to hurt, and an unknown pose stands", () => {
    expect(poseFor("worried")).toBe("hurt");
    expect(poseFor("dancing")).toBe("standing");
  });

  it("renders unknown ids without crashing", () => {
    const { container } = render(
      <svg>
        <Background id="volcano" />
        <Traveller pose="dancing" />
        <Prop id="unicorn" />
      </svg>,
    );
    expect(container.querySelector('[aria-label="Traveller, standing"]')).not.toBeNull();
  });

  it("draws every prop the Director can pick, and nothing for an unknown one", () => {
    for (const id of PROP_IDS) {
      const { container } = render(<svg><Prop id={id} /></svg>);
      expect(container.querySelector("svg")!.childElementCount, id).toBeGreaterThan(0);
    }
    const { container } = render(<svg><Prop id="unicorn" /></svg>);
    expect(container.querySelector("svg")!.childElementCount).toBe(0);
  });
});
