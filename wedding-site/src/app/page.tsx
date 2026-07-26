import Link from "next/link";
import { WEDDING } from "@/lib/wedding-info";

export default function HomePage() {
  return (
    <>
      <header className="sticky top-0 z-10 bg-cream/90 backdrop-blur border-b border-ink/10">
        <div className="mx-auto max-w-4xl px-6 py-4 flex items-center justify-between">
          <span className="font-heading text-lg">Tom &amp; Rachel</span>
          <Link
            href="/rsvp"
            className="rounded-full bg-terracotta px-5 py-2 text-sm font-medium text-cream hover:bg-terracotta-dark transition-colors"
          >
            RSVP
          </Link>
        </div>
      </header>

      <main className="flex-1">
        {/* Hero */}
        <section className="mx-auto max-w-4xl px-6 pt-16 pb-20 text-center">
          <div className="mx-auto mb-10 flex h-72 w-full max-w-xl items-center justify-center rounded-2xl border-2 border-dashed border-sage/40 bg-cream-dark">
            <div className="px-6 text-center text-ink/50">
              <p className="font-heading text-xl">Tom &amp; Rachel</p>
              <p className="mt-1 text-sm">Couple photo coming soon</p>
            </div>
          </div>
          <h1 className="font-heading text-4xl sm:text-5xl">Tom &amp; Rachel are getting married</h1>
          <p className="mt-4 text-lg text-ink/70">Friday 1 October 2027</p>
          <p className="mx-auto mt-6 max-w-lg text-ink/70">
            We can&rsquo;t wait to celebrate with you across a relaxed weekend at the barn.
            Scroll down for the details, and use your personal invite link to let us know
            you&rsquo;re coming.
          </p>
          <Link
            href="/rsvp"
            className="mt-8 inline-block rounded-full bg-sage px-8 py-3 text-cream font-medium hover:bg-sage-dark transition-colors"
          >
            RSVP now
          </Link>
        </section>

        {/* The weekend */}
        <section id="the-weekend" className="bg-cream-dark/60 py-16">
          <div className="mx-auto max-w-4xl px-6">
            <h2 className="font-heading text-3xl text-center">The weekend</h2>
            <div className="mt-10 grid gap-8 sm:grid-cols-2">
              <div className="rounded-2xl bg-cream p-6 shadow-sm">
                <p className="text-sm uppercase tracking-wide text-terracotta">{WEDDING.day1.label}</p>
                <h3 className="mt-1 font-heading text-2xl">{WEDDING.day1.date}</h3>
                <p className="mt-3 text-ink/80">{WEDDING.day1.venue}</p>
                <p className="mt-3 text-sm text-ink/60">
                  The wedding day itself — ceremony and celebrations at the barn.
                </p>
              </div>
              <div className="rounded-2xl bg-cream p-6 shadow-sm">
                <p className="text-sm uppercase tracking-wide text-terracotta">{WEDDING.day2.label}</p>
                <h3 className="mt-1 font-heading text-2xl">{WEDDING.day2.date}</h3>
                <p className="mt-3 text-ink/80">{WEDDING.day2.venue}</p>
                <p className="mt-1 text-ink/80">{WEDDING.day2.timeDisplay}</p>
                <p className="mt-3 rounded-lg bg-terracotta/10 px-3 py-2 text-sm text-terracotta-dark">
                  {WEDDING.day2.timeTbcNote}
                </p>
              </div>
            </div>
          </div>
        </section>

        {/* Where to stay */}
        <section id="staying" className="py-16">
          <div className="mx-auto max-w-4xl px-6">
            <h2 className="font-heading text-3xl text-center">Where to stay</h2>
            <div className="mt-10 grid gap-8 sm:grid-cols-2">
              <div className="rounded-2xl border border-ink/10 p-6">
                <h3 className="font-heading text-xl">{WEDDING.accommodation.house.title}</h3>
                <p className="mt-3 text-ink/70">{WEDDING.accommodation.house.body}</p>
              </div>
              <div className="rounded-2xl border border-ink/10 p-6">
                <h3 className="font-heading text-xl">{WEDDING.accommodation.hotel.title}</h3>
                <p className="mt-2 font-medium text-ink/90">{WEDDING.accommodation.hotel.name}</p>
                <p className="mt-3 text-ink/70">{WEDDING.accommodation.hotel.body}</p>
              </div>
            </div>
          </div>
        </section>

        {/* RSVP CTA */}
        <section className="bg-sage py-16 text-cream">
          <div className="mx-auto max-w-2xl px-6 text-center">
            <h2 className="font-heading text-3xl">Ready to RSVP?</h2>
            <p className="mt-3 text-cream/85">
              Use the personal link or invite code from your invitation to let us know who&rsquo;s coming.
            </p>
            <Link
              href="/rsvp"
              className="mt-6 inline-block rounded-full bg-cream px-8 py-3 font-medium text-sage-dark hover:bg-cream-dark transition-colors"
            >
              Go to RSVP
            </Link>
          </div>
        </section>
      </main>

      <footer className="py-8 text-center text-sm text-ink/50">
        Tom &amp; Rachel · 1 October 2027
      </footer>
    </>
  );
}
