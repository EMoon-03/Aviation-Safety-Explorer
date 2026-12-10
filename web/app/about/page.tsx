import Link from "next/link";

export const metadata = { title: "About | Aviation Safety Explorer" };

export default function About() {
  return (
    <article className="prose">
      <h1>About this site</h1>
      <p>
        Aviation Safety Explorer brings together two public collections of aviation safety reports and makes
        them searchable in one place. Pilots, mechanics and students can look up events like the one they’re
        worried about, read what happened, and see what caused it.
      </p>

      <h2>Where the reports come from</h2>
      <p>
        <strong>NTSB accident reports.</strong> The National Transportation Safety Board investigates civil
        aviation accidents in the United States and publishes its findings, including a probable cause for
        each accident.
      </p>
      <p>
        <strong>NASA ASRS incident reports.</strong> The Aviation Safety Reporting System collects voluntary,
        confidential reports from pilots, controllers, mechanics and others about incidents and close calls.
        These reports describe what happened but don’t come with an official cause.
      </p>

      <h2>How causes are assigned</h2>
      <p>
        For NTSB reports, the cause shown is the first finding the NTSB cited in its probable cause, grouped
        into broad categories such as aircraft power plant or pilot task performance. These are marked with a
        solid blue outline.
      </p>
      <p>
        NASA reports have no official cause, so a model trained on the NTSB reports predicts one from the
        report’s text. Predicted causes have a dashed magenta outline and show the model’s confidence. Low
        confidence predictions are labeled as guesses and left out of the trend charts.
      </p>

      <h2>How search works</h2>
      <p>
        Search ranks reports by how well they match your words, giving more weight to specific terms like
        “crankshaft” than common ones like “pilot.” Each report page lists similar reports found the same way.
      </p>

      <h2>Limits</h2>
      <ul>
        <li>This is an independent project, not an official NTSB, NASA or FAA product.</li>
        <li>Predicted causes can be wrong. Treat them as a starting point, not a finding.</li>
        <li>ASRS reports are voluntary, so their numbers reflect what people chose to report, not how often things happen.</li>
        <li>For official findings on any accident, read the NTSB docket.</li>
      </ul>

      <p><Link href="/">Search the reports</Link></p>
    </article>
  );
}
