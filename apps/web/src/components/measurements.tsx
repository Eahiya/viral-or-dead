import type { Features, Prediction } from "@/lib/api";
import { formatShare, formatTime } from "@/lib/chart";

const COLUMNS = [
  "Time",
  "Still watching",
  "Cuts",
  "Since last cut",
  "Motion",
  "Face",
  "Text characters",
  "Words said",
  "Loudness",
];

export function Measurements({
  prediction,
  features,
}: {
  prediction: Prediction;
  features: Features;
}) {
  return (
    <details className="max-w-4xl">
      <summary className="cursor-pointer text-lg font-semibold">
        Every second, as measured
      </summary>
      <div tabIndex={0} role="region" aria-label="Measurements" className="mt-4 overflow-x-auto">
        <table className="w-full min-w-4xl text-left text-sm">
          <thead className="text-muted">
            <tr>
              {COLUMNS.map((heading) => (
                <th key={heading} scope="col" className="py-2 pr-4 font-normal">
                  {heading}
                </th>
              ))}
            </tr>
          </thead>
          <tbody className="font-mono tabular-nums">
            {features.seconds.map((row, index) => (
              <tr key={row.second} className="border-t border-rule">
                <th scope="row" className="py-2 pr-4 font-normal">
                  {formatTime(row.second)}
                </th>
                <td>{formatShare(prediction.points[index + 1]?.retention ?? 0)}</td>
                <td>{row.cuts}</td>
                <td>{row.since_cut.toFixed(1)} s</td>
                <td>{(row.motion * 100).toFixed(1)}%</td>
                <td>{row.face_present ? "Yes" : "No"}</td>
                <td>{row.text_characters}</td>
                <td>{row.words ?? "No audio"}</td>
                <td>{row.loudness_db === null ? "No audio" : `${row.loudness_db.toFixed(0)} dB`}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="mt-4 text-sm text-muted">Rules version: {prediction.config_version}</p>
    </details>
  );
}
