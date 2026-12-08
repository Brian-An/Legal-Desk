import { ExternalLink } from "lucide-react";

// The provision on the publisher's own site, such as the Wisconsin Legislature.
export function PublisherLink({ href }: { href: string }) {
  return (
    <a className="publisher-link" href={href} target="_blank" rel="noopener noreferrer">
      Official text <ExternalLink size={14} aria-hidden="true" />
      <span className="sr-only"> (opens in a new tab)</span>
    </a>
  );
}
