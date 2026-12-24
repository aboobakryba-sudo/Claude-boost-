import type { AssessmentResponse } from "@/api/generated";

const sections: { key: keyof AssessmentResponse; label: string }[] = [
  { key: "facts", label: "Faits établis" },
  { key: "requirements", label: "Exigences réglementaires" },
  { key: "hypotheses", label: "Hypothèses" },
  { key: "recommendations", label: "Recommandations" },
];

export const AssessmentView = ({ assessment }: { assessment: AssessmentResponse }) => (
  <section aria-label="Évaluation structurée" className="rounded border p-3">
    <h3 className="mb-2 text-sm font-medium">Évaluation structurée</h3>
    <div className="grid gap-3 sm:grid-cols-2">
      {sections.map(({ key, label }) => {
        const items = assessment[key] ?? [];
        return (
          <div key={key}>
            <h4 className="text-xs font-semibold uppercase tracking-wide text-gray-600">{label}</h4>
            {items.length > 0 ? (
              <ul className="mt-1 list-disc pl-5 text-sm">
                {items.map((item, index) => <li key={`${index}-${item}`}>{item}</li>)}
              </ul>
            ) : (
              <p className="mt-1 text-sm text-gray-500">Non renseigné ou non vérifié.</p>
            )}
          </div>
        );
      })}
    </div>
  </section>
);
