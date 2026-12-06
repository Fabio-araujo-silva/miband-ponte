package org.slf4j;

/** Substituto mínimo do slf4j: o gerador de vetores não precisa de log. */
public interface Logger {
    default void debug(String msg, Object... args) {}
    default void info(String msg, Object... args) {}
    default void warn(String msg, Object... args) {}
    default void error(String msg, Object... args) {}
}
