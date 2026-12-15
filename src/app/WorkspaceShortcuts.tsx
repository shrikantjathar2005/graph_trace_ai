"use client";

import { useState } from "react";
import Link from "next/link";
import { Icon, type IconName } from "@/components/ui/Icons";
import styles from "./overview-motion.module.css";

const categories = ["All", "Explore", "Analyze"] as const;

const tools: {
  title: string;
  description: string;
  href: string;
  icon: IconName;
  category: Exclude<(typeof categories)[number], "All">;
}[] = [
  { title: "System Map", description: "Explore the knowledge graph", href: "/graph", icon: "map", category: "Explore" },
  { title: "Traceability", description: "Follow requirements to tests", href: "/traceability", icon: "trace", category: "Analyze" },
  { title: "Impact Analysis", description: "See what a change affects", href: "/impact", icon: "layers", category: "Analyze" },
  { title: "AI Assistant", description: "Ask about the codebase", href: "/chat", icon: "sparkles", category: "Explore" },
  { title: "Ingest Sources", description: "Add repository context", href: "/ingest", icon: "plug", category: "Explore" },
];

export function WorkspaceShortcuts() {
  const [category, setCategory] = useState<(typeof categories)[number]>("All");
  const visibleTools = category === "All" ? tools : tools.filter((tool) => tool.category === category);

  return (
    <section className={styles.gallery} aria-labelledby="workspace-tools-heading">
      <div className={styles.galleryHeader}>
        <h2 id="workspace-tools-heading">Workspace tools</h2>
        <div className={styles.filters} role="group" aria-label="Filter workspace tools">
          {categories.map((option) => (
            <button
              key={option}
              type="button"
              aria-controls="workspace-tool-cards"
              aria-pressed={category === option}
              onClick={() => setCategory(option)}
            >
              {option}
            </button>
          ))}
        </div>
      </div>
      <ul key={category} id="workspace-tool-cards" className={styles.cards}>
        {visibleTools.map((tool) => (
          <li key={tool.href} className={styles.cardItem}>
            <Link href={tool.href} className={styles.card}>
              <span className={styles.preview} aria-hidden="true">
                <Icon name={tool.icon} size={23} />
              </span>
              <span className={styles.cardCopy}>
                <strong>{tool.title}</strong>
                <small>{tool.description}</small>
              </span>
              <span className={styles.cardArrow} aria-hidden="true">
                <Icon name="arrow" size={14} />
              </span>
            </Link>
          </li>
        ))}
      </ul>
    </section>
  );
}
