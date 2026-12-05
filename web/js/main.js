import {iniciar as iniciar_base} from "./base.js";
import {iniciar as iniciar_tolerancias} from "./tolerancias.js";
import {iniciar as iniciar_parametros} from "./parametros.js";
import {iniciar as iniciar_formulario} from "./formulario.js";
import {iniciar as iniciar_alertas} from "./alertas.js";
import {iniciar as iniciar_conclusao} from "./conclusao.js";
import {iniciar as iniciar_itens} from "./itens.js";
import {iniciar as iniciar_acoes} from "./acoes.js";
import {iniciar as iniciar_bluesoft} from "./bluesoft.js";
import {iniciar as iniciar_danfe} from "./danfe.js";
import {iniciar as iniciar_efeitos} from "./efeitos.js";
import {iniciar as iniciar_trecho} from "./trecho.js";

// A ordem de início é a das antigas tags <script>.
iniciar_base();
iniciar_tolerancias();
iniciar_parametros();
iniciar_formulario();
iniciar_alertas();
iniciar_conclusao();
iniciar_itens();
iniciar_acoes();
iniciar_bluesoft();
iniciar_danfe();
iniciar_efeitos();
iniciar_trecho();
