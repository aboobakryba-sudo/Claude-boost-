import { describe, expect, test } from "bun:test";

import { render, screen } from "@testing-library/react";

import { AssessmentView } from "./assessment";

describe("structured assessment", () => {
  test("separates facts, requirements, hypotheses and recommendations", () => {
    render(
      <AssessmentView
        assessment={{
          facts: ["Un risque a été constaté."],
          requirements: ["Référence à vérifier."],
          hypotheses: ["Cause à confirmer."],
          recommendations: ["Faire valider le risque."],
        }}
      />,
    );

    expect(screen.getByText("Faits établis")).toBeTruthy();
    expect(screen.getByText("Exigences réglementaires")).toBeTruthy();
    expect(screen.getByText("Hypothèses")).toBeTruthy();
    expect(screen.getByText("Recommandations")).toBeTruthy();
    expect(screen.getByText("Cause à confirmer.")).toBeTruthy();
  });
});
