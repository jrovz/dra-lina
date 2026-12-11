"use client";

import { motion, MotionConfig } from "framer-motion";
import type { ReactNode } from "react";

/*
 * Aparición al desplazar: cada bloque entra suavemente cuando llega a la pantalla.
 * Si la persona tiene activado "reducir movimiento" en su sistema, MotionConfig
 * quita los desplazamientos y deja solo un fundido suave.
 */

const EASE = [0.21, 0.47, 0.32, 0.98] as const;

type Direction = "up" | "down" | "left" | "right" | "none";

const offset = (direction: Direction) => ({
    y: direction === "up" ? 40 : direction === "down" ? -40 : 0,
    x: direction === "left" ? 40 : direction === "right" ? -40 : 0,
});

interface AnimatedSectionProps {
    children: ReactNode;
    className?: string;
    delay?: number;
    direction?: Direction;
    id?: string;
}

export function AnimatedSection({ children, className = "", delay = 0, direction = "up", id }: AnimatedSectionProps) {
    return (
        <MotionConfig reducedMotion="user">
            <motion.div
                id={id}
                initial={{ opacity: 0, ...offset(direction) }}
                whileInView={{ opacity: 1, x: 0, y: 0 }}
                viewport={{ once: true, margin: "-80px" }}
                transition={{ duration: 0.7, delay, ease: EASE }}
                className={className}
            >
                {children}
            </motion.div>
        </MotionConfig>
    );
}

type ContainerTag = "div" | "ul" | "ol";
type ItemTag = "div" | "li";

/** Contenedor cuyos hijos `StaggerItem` aparecen uno tras otro. */
export function StaggerContainer({
    children,
    className = "",
    as = "div",
}: {
    children: ReactNode;
    className?: string;
    as?: ContainerTag;
}) {
    const MotionTag = motion[as];
    return (
        <MotionConfig reducedMotion="user">
            <MotionTag
                initial="hidden"
                whileInView="visible"
                viewport={{ once: true, margin: "-60px" }}
                variants={{
                    hidden: {},
                    visible: { transition: { staggerChildren: 0.12 } },
                }}
                className={className}
            >
                {children}
            </MotionTag>
        </MotionConfig>
    );
}

export function StaggerItem({
    children,
    className = "",
    as = "div",
}: {
    children: ReactNode;
    className?: string;
    as?: ItemTag;
}) {
    const MotionTag = motion[as];
    return (
        <MotionTag
            variants={{
                hidden: { opacity: 0, y: 28 },
                visible: {
                    opacity: 1,
                    y: 0,
                    transition: { duration: 0.55, ease: "easeOut" },
                },
            }}
            className={className}
        >
            {children}
        </MotionTag>
    );
}
