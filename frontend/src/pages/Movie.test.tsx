import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { FIXTURES, makeResult } from "../scenes/fixtures";
import { Movie } from "./Movie";

const result = makeResult([FIXTURES.covered, FIXTURES.partial, FIXTURES.disputed]);
const currentScene = () => screen.getByRole("button", { current: "step" }).getAttribute("aria-label");
const press = (key: string, target: Element = document.body) => fireEvent.keyDown(target, { key });
const autoplayOn = () => screen.getByRole("button", { name: /autoplay|pause/i }).getAttribute("aria-pressed");

afterEach(cleanup);

describe("player keyboard", () => {
  it("moves between scenes with the arrow keys", () => {
    render(<Movie result={result} />);
    expect(currentScene()).toBe("Scene 1: Covered");
    press("ArrowRight");
    expect(currentScene()).toBe("Scene 2: Partly covered");
    press("ArrowLeft");
    expect(currentScene()).toBe("Scene 1: Covered");
  });

  it("ignores the arrows while the drawer is open; Esc closes it and focus returns", () => {
    render(<Movie result={result} />);
    const readMore = screen.getByRole("button", { name: "Read more" });
    readMore.focus();
    fireEvent.click(readMore);
    const dialog = screen.getByRole("dialog");
    expect(dialog.getAttribute("aria-modal")).toBe("true");
    expect(document.activeElement).toBe(screen.getByRole("button", { name: "Close" }));

    press("ArrowRight", document.activeElement!);
    expect(currentScene()).toBe("Scene 1: Covered");

    press("Escape", document.activeElement!);
    expect(screen.queryByRole("dialog")).toBeNull();
    expect(document.activeElement).toBe(readMore);
  });

  it("keeps focus inside the drawer", () => {
    render(<Movie result={result} />);
    fireEvent.click(screen.getByRole("button", { name: "Read more" }));
    const dialog = screen.getByRole("dialog");
    const close = screen.getByRole("button", { name: "Close" });
    press("Tab", close);
    expect(dialog.contains(document.activeElement)).toBe(true);
    fireEvent.keyDown(document.activeElement!, { key: "Tab", shiftKey: true });
    expect(document.activeElement).toBe(close);
    fireEvent.keyDown(close, { key: "Tab", shiftKey: true });
    expect(dialog.contains(document.activeElement)).toBe(true);
  });

  it("toggles autoplay with Space, but not while a button has focus", () => {
    render(<Movie result={result} />);
    const before = autoplayOn();
    const readMore = screen.getByRole("button", { name: "Read more" });
    readMore.focus();
    press(" ", readMore);
    expect(autoplayOn()).toBe(before);
    press(" ");
    expect(autoplayOn()).not.toBe(before);
  });
});

describe("read more drawer", () => {
  it("shows both lawyers' arguments on a disputed scene", () => {
    render(<Movie result={makeResult([FIXTURES.disputed])} />);
    fireEvent.click(screen.getByRole("button", { name: "Read more" }));
    expect(screen.getByText("The arguments")).toBeTruthy();
    expect(screen.getByText("Insurer's lawyer")).toBeTruthy();
  });

  it("shows both lawyers' arguments on a vague scene", () => {
    render(<Movie result={makeResult([FIXTURES.vague])} />);
    fireEvent.click(screen.getByRole("button", { name: "Read more" }));
    expect(screen.getByText("The arguments")).toBeTruthy();
  });

  it("names the rejected citation on a couldn't verify scene", () => {
    render(<Movie result={makeResult([FIXTURES.unverifiedCitation])} />);
    fireEvent.click(screen.getByRole("button", { name: "Read more" }));
    expect(screen.getByText("Citations the checker rejected")).toBeTruthy();
    expect(screen.getByText(/— not in your policy|Quote not in/)).toBeTruthy();
  });
});

describe("rolling the credits", () => {
  it("offers Roll credits on the last scene", () => {
    const onCredits = vi.fn();
    render(<Movie result={result} onCredits={onCredits} />);
    expect(screen.queryByRole("button", { name: "Roll credits →" })).toBeNull();
    press("ArrowRight");
    press("ArrowRight");
    fireEvent.click(screen.getByRole("button", { name: "Roll credits →" }));
    expect(onCredits).toHaveBeenCalledOnce();
  });
});
