import { Link } from "react-router-dom";
import { ShieldCheck } from "lucide-react";

const UPDATED = "November 17, 2026";

function Section({ title, children }) {
  return (
    <section className="grid gap-2">
      <h2 className="text-lg font-bold tracking-tight">{title}</h2>
      <div className="grid gap-2 text-sm leading-relaxed text-muted-foreground [&_strong]:text-foreground">{children}</div>
    </section>
  );
}

/** Plain-language privacy policy. Keep it in step with what the server actually stores and shares. */
export default function PrivacyPage() {
  return (
    <article className="mx-auto grid w-full max-w-2xl gap-6 pb-8">
      <header className="grid gap-1">
        <h1 className="flex items-center gap-2 text-2xl font-extrabold tracking-tight">
          <ShieldCheck className="size-6 text-primary" />
          Privacy Policy
        </h1>
        <p className="text-sm text-muted-foreground">Last updated {UPDATED}</p>
        <p className="mt-2 text-sm">
          Replayd is a place to rate, review and share music. This page explains, in plain language, what we store,
          why, who can see it, and how to get a copy or delete it. Short version: we keep only what the app needs,
          there are no ads or tracking, and you can download or delete everything at any time.
        </p>
      </header>

      <Section title="What we store">
        <p>
          <strong>Your account:</strong> username and a one-way hash of your password (PBKDF2). We can't see your
          password, and nobody can turn the hash back into it.
        </p>
        <p>
          <strong>Your profile:</strong> display name, bio, profile picture, Top 4 albums and privacy settings.
        </p>
        <p>
          <strong>What you do on Replayd:</strong> reviews and ratings, who you follow, friends and friend requests,
          albums you add to your Top 4, and song previews you play (only if <em>Share what I play</em> is on).
        </p>
        <p>
          <strong>Last.fm (optional):</strong> if you connect it, your Last.fm username and whether you share your
          listening. Your listening history stays on Last.fm; Replayd fetches recent plays when a friend views them and
          keeps them in memory for about a minute.
        </p>
        <p>
          <strong>Login sessions:</strong> when you log in we store a one-way hash of a random session id, so your login
          can be ended on the server. Sessions expire after 7 days.
        </p>
      </Section>

      <Section title="Who can see it">
        <p>
          With a <strong>public profile</strong> (the default), anyone can see your profile, reviews, Top 4 and follower
          lists. With a <strong>private profile</strong>, only your friends can; everyone else sees just your name,
          picture and friend count.
        </p>
        <p>
          <strong>Friend activity</strong> (reviews, Top 4 changes, previews you play, and Last.fm listening if you share
          it) is shown only to your friends.
        </p>
        <p>
          <strong>Ratings</strong> from every account, public or private, are combined anonymously into album and song
          averages.
        </p>
        <p>
          <strong>Reports:</strong> if you report a review or account, admins see your username with the report so
          they can follow up. The person you reported doesn't. Admins can hide reviews and suspend accounts that
          break the rules, and every such action is logged.
        </p>
        <p>
          <strong>Admins</strong> can see a short-lived log of recent requests (page, time and username) to keep the
          service running. It holds the last 500 requests in memory and is cleared whenever the server restarts.
        </p>
      </Section>

      <Section title="Cookies">
        <p>
          We use <strong>one cookie</strong>, which keeps you logged in. It can't be read by page scripts or sent from
          other websites. There are no advertising, analytics or third-party tracking cookies.
        </p>
      </Section>

      <Section title="Other services involved">
        <p>
          <strong>Apple (iTunes Search API):</strong> we use it to find music. Album art and 30-second previews load
          straight from Apple's servers, so Apple sees your IP address when your browser loads them.
        </p>
        <p>
          <strong>Last.fm:</strong> only if you connect it, under Last.fm's own privacy policy.
        </p>
        <p>
          <strong>Hosting and database providers</strong> run the servers and store the data. Data is encrypted in
          transit (HTTPS) and at rest by the database provider.
        </p>
        <p>We don't sell your data or share it with anyone else.</p>
      </Section>

      <Section title="Your choices">
        <p>
          In{" "}
          <Link to="/settings" className="font-medium text-primary hover:underline">
            Settings
          </Link>{" "}
          you can make your profile private, stop sharing what you play, hide from people search, disconnect Last.fm,
          remove your picture, log out on all devices, <strong>download a copy of all your data</strong>, and{" "}
          <strong>delete your account</strong>.
        </p>
        <p>
          Deleting your account removes everything listed above straight away and takes your ratings out of album
          averages. Copies may remain in the database provider's encrypted backups for a short time until those
          backups expire.
        </p>
      </Section>

      <Section title="Children">
        <p>Replayd isn't meant for children under 13, and we don't knowingly collect their data.</p>
      </Section>

      <Section title="Changes and contact">
        <p>
          If this policy changes, we'll update the date at the top. Questions? Contact the Replayd team through the
          project's GitHub repository.
        </p>
      </Section>
    </article>
  );
}
