import { describe, expect, test } from "bun:test";

import { render, screen } from "@testing-library/react";

import { ProactiveCoaching } from "./proactive-coaching";

describe("proactive coaching", () => {
  test("displays a written suggestion in a non-modal live region", () => {
    render(
      <ProactiveCoaching
        suggestions={[{ kind: "contradiction", text: "Vérifiez le planning avec les deux participants." }]}
      />,
    );

    const region = screen.getByLabelText("Suggestions du coach");
    expect(region.getAttribute("aria-live")).toBe("polite");
    expect(screen.getByText("Point à vérifier")).toBeTruthy();
    expect(screen.getByText("Vérifiez le planning avec les deux participants.")).toBeTruthy();
  });

  test("identifies the local fallback and its source", () => {
    render(
      <ProactiveCoaching
        suggestions={[{ kind: "action", text: "Confirmez le responsable.", source: "local_rules", fallback: true }]}
      />,
    );

    expect(screen.getByText(/secours local/)).toBeTruthy();
    expect(screen.queryByText(/Source : local_rules/)).toBeNull();
  });

  test("stays hidden when there is no suggestion", () => {
    const { container } = render(<ProactiveCoaching suggestions={[]} />);
    expect(container.firstChild).toBeNull();
  });
});
