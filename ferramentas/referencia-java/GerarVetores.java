import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.List;
import java.util.Random;

import nodomain.freeyourgadget.gadgetbridge.service.devices.huami.Huami2021ChunkedDecoder;
import nodomain.freeyourgadget.gadgetbridge.service.devices.huami.Huami2021ChunkedEncoder;
import nodomain.freeyourgadget.gadgetbridge.service.devices.huami.zeppos.services.ZeppOsJsMessage;
import nodomain.freeyourgadget.gadgetbridge.util.CryptoUtils;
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
        gravar(destino.resolve("chunks.json"), vetoresChunks());
        gravar(destino.resolve("auth.json"), vetoresAuth());
        gravar(destino.resolve("mensagens_app.json"), vetoresMensagensApp());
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

    // ------------------------------------------------------------------ pedaços (chunked 2021)

    /**
     * Cenários: um Encoder por cenário, vários envios seguidos (handle e sequência avançam).
     * Para cada envio grava os pedaços do Encoder original e o que o Decoder original
     * remonta a partir deles.
     */
    static String vetoresChunks() {
        final Random rnd = new Random(2021);
        final int[] mtus = {23, 23, 247, 100};
        final List<String> cenarios = new ArrayList<>();
        for (int c = 0; c < mtus.length; c++) {
            final int mtu = mtus[c];
            final byte[] chave = new byte[16];
            rnd.nextBytes(chave);
            final int seqInicial = rnd.nextInt();
            final Huami2021ChunkedEncoder enc = new Huami2021ChunkedEncoder(mtu);
            enc.setEncryptionParameters(seqInicial, chave);

            final List<String> envios = new ArrayList<>();
            final int[] tamanhos = {1, 9, 16, 17, 52, 200, 600, 0};
            for (int e = 0; e < tamanhos.length; e++) {
                final byte[] dados = new byte[tamanhos[e]];
                rnd.nextBytes(dados);
                final boolean cripto = (e + c) % 2 == 1;
                final short endpoint = (short) (e % 3 == 0 ? 0x00a0 : (e % 3 == 1 ? 0x0082 : 0x1234));

                final List<byte[]> pedacos = new ArrayList<>();
                enc.write(pedacos::add, endpoint, dados, true, cripto);

                final Object[] recebido = new Object[3];
                final Huami2021ChunkedDecoder dec = new Huami2021ChunkedDecoder(
                        (type, payload) -> {
                            recebido[0] = type & 0xffff;
                            recebido[1] = payload;
                        }, true);
                dec.setEncryptionParameters(chave);
                boolean pedeAck = false;
                for (byte[] p : pedacos) pedeAck = dec.decode(p);

                final List<String> hexPedacos = new ArrayList<>();
                for (byte[] p : pedacos) hexPedacos.add('"' + hex(p) + '"');
                envios.add(obj(
                        "endpoint", endpoint & 0xffff,
                        "dados", hex(dados),
                        "criptografar", cripto,
                        "pedacos", new Cru("[" + String.join(", ", hexPedacos) + "]"),
                        "decodificado_endpoint", recebido[0],
                        "decodificado_dados", hex((byte[]) recebido[1]),
                        "ultimo_pede_ack", pedacos.isEmpty() ? null : pedeAck));
            }
            cenarios.add(obj(
                    "mtu", mtu,
                    "chave_sessao", hex(chave),
                    "seq_inicial", Integer.toUnsignedString(seqInicial),
                    "envios", new Cru(lista(envios))));
        }
        return lista(cenarios);
    }

    // ------------------------------------------------------------------ autenticação

    /**
     * InitOperation2021 depende do Android, então aqui vão as MESMAS contas dele
     * (copiadas de doPerform/handle2021Payload) usando ECDH_B163 e CryptoUtils originais.
     * A "pulseira" é simulada com um segundo par de chaves.
     */
    static String vetoresAuth() throws Exception {
        final Random rnd = new Random(82);
        final List<String> casos = new ArrayList<>();
        while (casos.size() < 6) {
            final byte[] authKey = new byte[16];
            final byte[] privPc = new byte[24];
            final byte[] privPulseira = new byte[24];
            final byte[] aleatorio = new byte[16];
            rnd.nextBytes(authKey);
            rnd.nextBytes(privPc);
            rnd.nextBytes(privPulseira);
            rnd.nextBytes(aleatorio);
            final byte[] publicEC = ECDH_B163.ecdh_generate_public(privPc.clone());
            final byte[] publicPulseira = ECDH_B163.ecdh_generate_public(privPulseira.clone());
            if (publicEC == null || publicPulseira == null) continue;

            // doPerform
            final byte[] sendPubKeyCommand = new byte[48 + 4];
            sendPubKeyCommand[0] = 0x04;
            sendPubKeyCommand[1] = 0x02;
            sendPubKeyCommand[2] = 0x00;
            sendPubKeyCommand[3] = 0x02;
            System.arraycopy(publicEC, 0, sendPubKeyCommand, 4, 48);

            // resposta da pulseira: 10 04 01 + aleatório + pública
            final byte[] desafio = new byte[3 + 16 + 48];
            desafio[0] = 0x10;
            desafio[1] = 0x04;
            desafio[2] = 0x01;
            System.arraycopy(aleatorio, 0, desafio, 3, 16);
            System.arraycopy(publicPulseira, 0, desafio, 19, 48);

            // handle2021Payload
            final byte[] remotePublicEC = new byte[48];
            final byte[] remoteRandom = new byte[16];
            final byte[] finalSharedSessionAES = new byte[16];
            System.arraycopy(desafio, 3, remoteRandom, 0, 16);
            System.arraycopy(desafio, 19, remotePublicEC, 0, 48);
            final byte[] sharedEC = ECDH_B163.ecdh_generate_shared(privPc.clone(), remotePublicEC);
            final int encryptedSequenceNumber = (sharedEC[0] & 0xff) | ((sharedEC[1] & 0xff) << 8) | ((sharedEC[2] & 0xff) << 16) | ((sharedEC[3] & 0xff) << 24);
            for (int i = 0; i < 16; i++) {
                finalSharedSessionAES[i] = (byte) (sharedEC[i + 8] ^ authKey[i]);
            }
            final byte[] encryptedRandom1 = CryptoUtils.encryptAES(remoteRandom, authKey);
            final byte[] encryptedRandom2 = CryptoUtils.encryptAES(remoteRandom, finalSharedSessionAES);
            final byte[] command = new byte[33];
            command[0] = 0x05;
            System.arraycopy(encryptedRandom1, 0, command, 1, 16);
            System.arraycopy(encryptedRandom2, 0, command, 17, 16);

            casos.add(obj(
                    "auth_key", hex(authKey),
                    "priv_pc", hex(privPc),
                    "mensagem_inicial", hex(sendPubKeyCommand),
                    "desafio", hex(desafio),
                    "priv_pulseira", hex(privPulseira),
                    "resposta_desafio", hex(command),
                    "seq_inicial", Integer.toUnsignedString(encryptedSequenceNumber),
                    "chave_sessao", hex(finalSharedSessionAES)));
        }
        return lista(casos);
    }

    // ------------------------------------------------------------------ mensagens de app (0x00a0)

    /** Usa o ZeppOsJsMessage do PR #7290: SHAKE da pulseira -> parse -> encodeOpenAck, e encodeMessage. */
    static String vetoresMensagensApp() {
        final Random rnd = new Random(1004);
        final int[] appIds = {391257, 3266002, 1110377, 0x7fffffff, 0x80000001};
        final List<String> casos = new ArrayList<>();
        for (int appId : appIds) {
            final int portaApp = 20 + rnd.nextInt(5);
            // SHAKE como o shared/message.js da pulseira monta: corpo = [appId & 0xff]
            final java.nio.ByteBuffer shake = java.nio.ByteBuffer.allocate(17).order(java.nio.ByteOrder.LITTLE_ENDIAN);
            shake.put((byte) 0x01).put((byte) 0x01).putShort((short) 1).putShort((short) portaApp)
                    .putShort((short) 0).putInt(appId).putInt(0).put((byte) appId);
            final ZeppOsJsMessage.Frame quadro = ZeppOsJsMessage.parse(shake.array());

            final byte[] corpo = new byte[rnd.nextInt(40)];
            rnd.nextBytes(corpo);
            casos.add(obj(
                    "app_id", Integer.toUnsignedString(appId),
                    "porta_app", portaApp,
                    "shake", hex(shake.array()),
                    "lido_tipo", quadro.type,
                    "lido_port1", quadro.port1,
                    "lido_app_id", Integer.toUnsignedString(quadro.appId),
                    "lido_corpo", hex(quadro.body),
                    "resposta_shake", hex(ZeppOsJsMessage.encodeOpenAck(quadro)),
                    "corpo", hex(corpo),
                    "mensagem", hex(ZeppOsJsMessage.encodeMessage(appId, portaApp, corpo))));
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

    /** Trecho que já é JSON (lista, objeto) e deve entrar sem aspas. */
    record Cru(String json) {
        @Override
        public String toString() {
            return json;
        }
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
