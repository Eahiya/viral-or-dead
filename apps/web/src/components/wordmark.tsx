/** The letters lose width as the name goes on, the way a reel loses viewers. */
export function Wordmark() {
  return (
    <p className="flex items-baseline gap-[0.3em] font-display text-xl font-extrabold">
      <span className="[font-stretch:150%]">Viral</span>
      <span className="[font-stretch:90%]">or</span>
      <span className="[font-stretch:50%]">Dead</span>
    </p>
  );
}
