import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.List;
import java.util.Random;

import nodomain.freeyourgadget.gadgetbridge.util.ECDH_B163;

/**
 * Roda as classes originais do Gadgetbridge com entradas fixas (sementes determinísticas)
 * e grava entradas + saídas em JSON. Os testes Python precisam reproduzir tudo byte a byte.
 */
public class GerarVetores {

    public static void main(String[] args) throws Exception {
        final Path destino = Path.of(args.length > 0 ? args[0] : "tests/vetores");
        Files.createDirectories(destino);
        gravar(destino.resolve("ecdh.json"), vetoresEcdh());
    }

    // ------------------------------------------------------------------ ECDH B-163

    static String vetoresEcdh() {
        final Random rnd = new Random(163);
        final List<String> casos = new ArrayList<>();
        for (int i = 0; i < 12; i++) {
            final byte[] privA = new byte[24];
            final byte[] privB = new byte[24];
            rnd.nextBytes(privA);
            rnd.nextBytes(privB);
            if (i == 0) {
                // força o caso "número aleatório pequeno demais" (grau < 81)
                java.util.Arrays.fill(privA, 10, 24, (byte) 0);
            }
            final byte[] pubA = ECDH_B163.ecdh_generate_public(privA.clone());
            final byte[] pubB = ECDH_B163.ecdh_generate_public(privB.clone());
            final byte[] shared = (pubA != null && pubB != null)
                    ? ECDH_B163.ecdh_generate_shared(privA.clone(), pubB)
                    : null;
            casos.add(obj(
                    "priv_a", hex(privA),
                    "pub_a", hex(pubA),
                    "priv_b", hex(privB),
                    "pub_b", hex(pubB),
                    "shared_ab", hex(shared)));
        }
        return lista(casos);
    }

    // ------------------------------------------------------------------ JSON mínimo

    static String hex(byte[] data) {
        if (data == null) return null;
        final StringBuilder sb = new StringBuilder();
        for (byte b : data) sb.append(String.format("%02x", b));
        return sb.toString();
    }

    /** Objeto JSON a partir de pares chave/valor; valores String viram string, null vira null, o resto vai cru. */
    static String obj(Object... kv) {
        final StringBuilder sb = new StringBuilder("{");
        for (int i = 0; i < kv.length; i += 2) {
            if (i > 0) sb.append(", ");
            sb.append('"').append(kv[i]).append("\": ");
            final Object v = kv[i + 1];
            if (v == null) sb.append("null");
            else if (v instanceof String) sb.append('"').append(v).append('"');
            else sb.append(v);
        }
        return sb.append('}').toString();
    }

    static String lista(List<String> itens) {
        return "[\n  " + String.join(",\n  ", itens) + "\n]\n";
    }

    static void gravar(Path arquivo, String conteudo) throws IOException {
        Files.writeString(arquivo, conteudo, StandardCharsets.UTF_8);
        System.out.println("gravado " + arquivo);
    }
}
