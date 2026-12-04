"""Build 5,000 distinct Spanish entries from licensed source downloads.
Usage: python scripts/import_dictionary.py path/to/spanish-ru.jsonl path/to/es_50k.txt
See data/SOURCES.md. Source files are not needed at runtime.
"""
import collections
import hashlib
import importlib.util
import json
from pathlib import Path
import re
import sys
import unicodedata
from urllib.parse import quote

ROOT = Path(__file__).resolve().parents[1]
# These word overrides disambiguate common homographs before broad topic rules.
TOPIC_WORDS = {
 'Семья и люди': 'familia padre madre hermano hermana hijo hija abuelo abuela nieto nieta tío tía primo prima esposo esposa marido mujer hombre niño niña bebé adulto persona gente vecino vecina joven anciano pareja adolescente pariente matrimonio viudo viuda sobrino sobrina gemelo mellizo suegro suegra yerno nuera padrastro madrastra bisabuelo humanidad ciudadano',
 'Еда': 'comida bebida cocina cocinar comer beber desayuno almuerzo cena merienda hambre sed restaurante menú camarero receta ingrediente sal azúcar aceite vinagre harina huevo carne vaca cerdo pollo pescado marisco fruta verdura tomate patata papa cebolla ajo zanahoria lechuga ensalada sopa arroz pasta pan queso leche mantequilla yogur nata helado pastel tarta galleta chocolate caramelo dulce miel mermelada manzana pera naranja limón plátano banana uva fresa cereza melocotón melón sandía piña aguacate aceituna nuez almendra café té cerveza vino zumo jugo refresco botella vaso taza plato tenedor cuchara cuchillo servilleta olla sartén horno nevera congelador pimienta canela perejil albahaca salchicha jamón atún salmón bacalao pulpo gamba camarón mejillón lenteja garbanzo judía frijol guisante maíz trigo avena cebada centeno espinaca brócoli col repollo coliflor calabaza pepino berenjena calabacín pimiento champiñón seta',
 'Дом и быт': 'hogar habitación dormitorio salón comedor baño ducha bañera lavabo inodoro cocina pasillo escalera puerta ventana pared suelo techo tejado balcón terraza jardín garaje sótano ático habitación cama almohada manta sábana colchón armario cómoda estantería escritorio silla mesa sofá sillón alfombra cortina espejo lámpara bombilla enchufe llave cerradura limpieza limpiar lavar barrer fregar escoba fregona jabón detergente toalla esponja cepillo basura cubo lavadora lavavajillas plancha aspiradora ventilador calefacción chimenea calefactor apartamento piso vivienda domicilio alquiler mudanza mueble cajón',
 'В городе': 'ciudad pueblo barrio calle avenida plaza parque puente edificio monumento museo biblioteca farmacia hospital banco oficina iglesia catedral ayuntamiento aeropuerto puerto estación parada mercado supermercado tienda hotel hostal teatro cine colegio universidad escuela fábrica taller comisaría acera semáforo cruce esquina aparcamiento estacionamiento fuente estatua carretera autopista túnel rotonda urbanización rascacielos ascensor cementerio gasolinera peluquería panadería carnicería pescadería librería ferretería zapatería',
 'Транспорт и путешествия': 'viaje viajar turista turismo vacaciones excursión destino pasaporte visado visa maleta equipaje mochila reserva reservar alojamiento recepción llegada salida aduana frontera avión vuelo piloto tripulación pasajero tren ferrocarril autobús bus metro tranvía taxi coche automóvil vehículo camión moto motocicleta bicicleta barco buque lancha bote velero crucero ferry billete boleto ida vuelta retraso retrasar despegar aterrizar conducir conductor combustible gasolina diésel motor volante rueda neumático freno embrague acelerador marcha velocidad tráfico atasco mapa ruta camino dirección trayecto transporte navegar navegación',
 'Покупки и деньги': 'dinero precio coste costo comprar vender pagar pago cobro cobrar venta compra descuento oferta rebaja recibo factura billete moneda efectivo tarjeta crédito débito deuda préstamo interés presupuesto ahorro ahorrar gasto gastar ingreso impuesto tasa salario sueldo ganancia beneficio pérdida cartera monedero billetera caja cajero cliente consumidor proveedor comercio negocio empresa producto mercancía bolsa paquete entrega devolver devolución garantía calidad cantidad caro barato gratuito gratis euro dólar rublo peso céntimo centavo riqueza rico pobre pobreza fortuna efectivo',
 'Работа и профессии': 'trabajar empleo empleado empleada empleador trabajador trabajadora jefe jefa director gerente secretaria secretario reunión entrevista contrato jornada horario turno carrera profesión oficio experiencia habilidad capacidad responsabilidad tarea proyecto equipo colega compañero compañera abogado abogada médico médica enfermero enfermera profesor profesora maestro maestra ingeniero ingeniera arquitecto arquitecta programador programadora agricultor granjero pescador cocinero cocinera camarero camarera vendedor vendedora dependiente peluquero peluquera carpintero fontanero electricista mecánico bombero policía militar soldado periodista escritor escritora traductor intérprete artista actor actriz cantante músico pintor pintora fotógrafo fotógrafa científico investigador investigadora diseñador diseñadora contable economista veterinario dentista cirujano cirujana desempleo jubilación huelga sindicato currículum curriculum entrevista',
 'Учёба и языки': 'estudiar estudiar estudio estudiante alumno alumna clase curso lección asignatura examen prueba nota calificación educación enseñanza aprendizaje conocimiento saber aprender enseñar leer escribir lectura escritura libro cuaderno papel lápiz bolígrafo pluma goma regla tijeras pizarra tiza diccionario enciclopedia página capítulo párrafo frase oración palabra letra alfabeto abecedario vocal consonante acento sílaba pronunciación pronunciar idioma lengua español castellano ruso inglés francés alemán italiano portugués chino japonés árabe traducción traducir gramática vocabulario verbo sustantivo adjetivo adverbio pronombre preposición conjugación singular plural masculino femenino significado definición pregunta respuesta ejercicio deberes diploma título beca semestre trimestre recreo facultad instituto academia aula conferencia seminario tesis',
 'Тело и здоровье': 'cuerpo cabeza cara rostro ojo oreja oído nariz boca labio lengua diente muela encía garganta cuello hombro brazo codo muñeca mano dedo uña pecho espalda cintura barriga vientre abdomen pierna rodilla tobillo pie talón corazón pulmón hígado riñón estómago intestino cerebro hueso músculo piel sangre vena arteria nervio pelo cabello salud enfermedad enfermo enferma sano sana dolor doler fiebre tos resfriado gripe infección alergia herida lesión fractura quemadura medicina medicamento pastilla píldora jarabe vacuna inyección tratamiento consulta diagnóstico síntoma operación cirugía urgencia emergencia ambulancia paciente receta curar sanar respirar respirar respiración latido pulso presión tensión dormir sueño descanso cansancio cansado embarazo embarazada nacimiento nacer morir muerte vida dieta vitamina proteína grasa caloría higiene recuperación discapacidad ciego sordo mudo estreñimiento diarrea vómito náusea virus bacteria cáncer tumor diabetes asma',
 'Одежда и внешность': 'ropa vestir vestirse vestido falda pantalón pantalones camisa camiseta blusa jersey suéter chaqueta abrigo cazadora chaleco traje uniforme vaquero jeans calcetín media zapato zapatilla bota sandalia tacón gorra sombrero bufanda guante cinturón corbata pañuelo gafas reloj anillo pendiente collar pulsera joya joyería oro plata maquillaje perfume cosmético peinado barba bigote rubio moreno pelirrojo calvo rizado liso talla tamaño moda elegante belleza bello guapo hermoso feo tejido algodón lana seda cuero botón cremallera bolsillo manga capucha pijama bañador bikini braga calzoncillo sujetador sostén delantal',
 'Эмоции и характер': 'emoción sentimiento sentir alegría felicidad feliz contento tristeza triste pena dolor miedo temor terror sorpresa sorprendido asombro enfado ira rabia enojo odio amor querer cariño afecto ternura pasión deseo desear esperanza esperar ilusión decepción frustración vergüenza culpa orgullo envidia celos calma tranquilo tranquilidad paz nervioso ansiedad angustia preocupación preocupación preocuparse valentía valiente cobarde cobardía paciencia paciente impaciente generoso egoísta amable simpático antipático honesto sincero mentiroso tímido sociable divertido aburrido serio optimista pesimista inteligente tonto listo sabio prudente humilde arrogante perezoso trabajador carácter personalidad humor ánimo confianza desconfiar confiar curiosidad curioso respeto respetar admiración admirar gratitud satisfacción placer disfrutar reír llorar sonreír sonrisa risa llanto',
 'Общение и отношения': 'comunicación comunicar conversar conversación hablar decir contar preguntar responder contestar explicar escuchar oír gritar susurrar cantar saludar despedir felicitar agradecer disculpa disculpar perdonar prometer invitar invitación aceptar rechazar discutir debate discusión opinión consejo aconsejar sugerir sugerencia proponer propuesta convencer persuadir acuerdo desacuerdo amistad amigo amiga enemigo enemiga relación contacto encuentro cita reunión abrazo abrazar beso besar saludo bienvenida despedida mensaje carta correo noticia información informar secreto mentir mentira verdad chiste broma bromear llamada llamar diálogo discurso voz silencio señal gesto expresión diálogo comunicación',
 'Животные': 'animal perro perra gato gata cachorro gatito caballo yegua potro burro asno mula vaca toro buey ternero oveja carnero cordero cabra cerdo cochinillo gallo gallina pollito pato ganso pavo conejo liebre ratón rata hámster hamster cobaya pájaro ave águila halcón búho lechuza loro paloma gorrión golondrina cuervo cisne flamenco pingüino avestruz león tigre pantera leopardo guepardo elefante jirafa cebra rinoceronte hipopótamo mono gorila chimpancé oso lobo zorro ciervo alce reno jabalí erizo ardilla murciélago canguro koala panda cocodrilo lagarto lagartija serpiente víbora tortuga rana sapo pez tiburón ballena delfín foca morsa medusa pulpo calamar cangrejo langosta camarón insecto mosca mosquito abeja avispa hormiga mariposa polilla escarabajo saltamontes grillo cucaracha araña escorpión gusano caracol babosa mascota zoológico manada rebaño nido ala pluma pico garra cola pata piel escama cuerno',
 'Растения и сад': 'planta árbol arbusto hierba césped flor hoja rama raíz tronco corteza semilla fruto pétalo tallo espina brote musgo helecho hongo seta roble pino abeto abedul haya olmo álamo sauce palmera olivo manzano peral naranjo limonero cerezo almendro castaño nogal rosa tulipán margarita girasol clavel lirio orquídea lavanda jazmín cactus bambú menta romero tomillo albahaca perejil cultivo cultivar sembrar plantar regar cosecha cosechar riego abono fertilizante huerto maceta invernadero jardinería botánica vegetación bosque selva madera',
 'Природа и география': 'naturaleza tierra mundo planeta continente país región provincia isla península costa playa mar océano río lago laguna estanque arroyo cascada fuente montaña monte colina valle llanura meseta desierto bosque selva pradera campo paisaje horizonte cielo sol luna estrella nube arena piedra roca cueva volcán terremoto marea ola corriente acantilado glaciar iceberg nieve hielo polo norte sur este oeste oriental occidental geografía geología ecología ambiente medioambiente contaminación recurso energía petróleo gas carbón electricidad incendio fuego llama humo ceniza agua viento aire atmósfera gravedad espacio universo cosmos satélite galaxia',
 'Погода и климат': 'tiempo clima meteorología pronóstico temperatura calor frío fresco templado cálido humedad húmedo seco lluvia llover llovizna tormenta trueno relámpago rayo granizo granizar nevar nevada neblina niebla bruma nublado soleado despejado nuboso arcoíris viento ventoso brisa huracán tornado ciclón inundación sequía helada escarcha amanecer atardecer anochecer bochorno rocío chaparrón chubasco avalancha',
 'Время и календарь': 'tiempo fecha calendario reloj segundo minuto hora día semana mes año siglo milenio década lunes martes miércoles jueves viernes sábado domingo enero febrero marzo abril mayo junio julio agosto septiembre octubre noviembre diciembre primavera verano otoño invierno mañana tarde noche madrugada mediodía medianoche ayer hoy mañana anteayer pasado presente futuro temprano tarde pronto luego ahora después antes siempre nunca jamás todavía aún ya mientras durante entonces momento instante rato duración período periodo temporada época edad cumpleaños aniversario cita puntual retraso frecuencia diario semanal mensual anual reciente antiguo moderno nuevo viejo anterior siguiente próximo último primero principio comienzo final fin comenzar empezar terminar acabar continuar continuar esperar durar transcurrir',
 'Числа и измерения': 'cero uno dos tres cuatro cinco seis siete ocho nueve diez once doce trece catorce quince dieciséis diecisiete dieciocho diecinueve veinte treinta cuarenta cincuenta sesenta setenta ochenta noventa cien ciento doscientos trescientos cuatrocientos quinientos seiscientos setecientos ochocientos novecientos mil millón billón número cifra cantidad total suma resta multiplicación división mitad doble triple cuarto tercio par impar entero decimal fracción porcentaje proporción medida medir metro centímetro milímetro kilómetro gramo kilogramo kilo tonelada litro mililitro volumen longitud altura anchura profundidad distancia superficie área peso masa grado unidad docena centena millar centésimo milésimo',
 'Цвета и формы': 'color rojo naranja amarillo verde azul violeta morado rosa rosado blanco negro gris marrón pardo castaño dorado plateado turquesa celeste beige púrpura lila oscuro claro brillante mate transparente opaco forma círculo cuadrado triángulo rectángulo óvalo rombo esfera cubo cono cilindro redondo circular triangular rectangular esférico cúbico ovalado plano recto curvo ancho estrecho largo corto alto bajo grande pequeño enorme diminuto grueso delgado fino espeso liso rugoso áspero suave duro blando sólido líquido gaseoso vertical horizontal diagonal paralelo perpendicular simétrico simetría línea punto ángulo borde esquina centro lado curva superficie',
 'Спорт и игры': 'deporte deportivo atleta entrenador entrenar entrenamiento ejercicio competición competencia torneo campeonato partido equipo jugador jugar juego juguete pelota balón raqueta red portería gol fútbol baloncesto balonmano voleibol tenis pádel béisbol rugby golf hockey esquí patinaje patinar natación nadar carrera correr atletismo gimnasia ciclismo boxeo lucha judo karate yoga pilates ajedrez dama dominó dado carta naipe rompecabezas puzzle consola videojuego ganar perder victoria derrota empate premio medalla campeón récord estadio piscina cancha pista gimnasio árbitro afición aficionado hincha pesca caza escalada surf vela remo bolos billar acrobacia',
 'Культура и искусство': 'cultura arte artista música canción melodía ritmo sonido nota concierto orquesta banda coro guitarra piano violín violonchelo flauta trompeta tambor batería instrumento danza baile bailar teatro actor actriz escena escenario espectáculo público audiencia cine película cortometraje documental comedia drama tragedia serie televisión radio fotografía foto cámara pintura cuadro pintar dibujo dibujar escultura estatua retrato paisaje exposición galería museo literatura novela cuento relato historia poesía poema poeta autor escritor libro revista periódico editorial edición publicar publicación diseño creatividad crear imaginación estilo moda tradición festival carnaval fiesta celebración celebrar cumpleaños boda ceremonia ópera ballet circo magia mago títere marioneta',
 'Технологии и связь': 'tecnología técnica ordenador computadora computador portátil tableta tablet móvil celular teléfono smartphone pantalla teclado ratón impresora escáner altavoz auricular micrófono cargador batería pila cable enchufe interruptor botón máquina aparato dispositivo herramienta equipo programa programación software hardware aplicación archivo fichero carpeta documento dato datos información internet web sitio página navegador buscador búsqueda enlace vínculo contraseña usuario cuenta correo email mensaje red conexión conectar desconectar descargar subir instalar actualizar actualización servidor base nube memoria disco unidad procesador chip circuito electrónica electrónico digital analógico automático robot inteligencia artificial algoritmo código señal antena satélite transmisión receptor emisor electricidad eléctrico voltaje corriente resistencia energía potencia motor generador turbina bombilla lámpara diodo láser radar sensor termostato cámara vídeo video grabar grabación imprimir copiar pegar borrar guardar enviar recibir pulsar hacer clic wifi bluetooth',
 'Наука и материалы': 'ciencia científico física química biología matemática matemáticas geometría astronomía geología investigación investigar experimento experimentar teoría hipótesis método análisis analizar síntesis resultado conclusión evidencia prueba descubrimiento descubrir invento inventar laboratorio microscopio telescopio átomo molécula electrón protón neutrón partícula célula tejido órgano organismo bacteria virus gen genética evolución especie género familia elemento compuesto sustancia material metal mineral acero hierro aluminio cobre bronce latón estaño plomo zinc níquel cobalto titanio mercurio oro plata platino cristal vidrio plástico goma caucho resina cemento hormigón ladrillo yeso cal arcilla cerámica porcelana papel cartón tejido fibra carbón carbono oxígeno hidrógeno nitrógeno helio cloro sodio potasio calcio azufre fósforo silicio ácido base sal solución mezcla disolución reacción radiación onda frecuencia fuerza presión energía calor temperatura velocidad aceleración magnetismo imán luz óptica lente prisma espectro',
 'Общество и закон': 'sociedad social comunidad población pueblo nación estado gobierno presidente ministro diputado senador parlamento congreso partido política político elección elegir votar voto democracia república monarquía rey reina príncipe princesa poder autoridad administración funcionario ciudadano ciudadanía nacionalidad derecho deber ley legal ilegal legislación constitución norma regla reglamento justicia juez tribunal juicio abogado fiscal acusación acusado testigo testimonio delito crimen criminal delincuente ladrón robo robar asesinato asesino matar violencia agresión amenaza amenazar seguridad peligro proteger protección defensa defender policía comisaría cárcel prisión preso castigo pena multa sanción libertad igualdad solidaridad paz guerra ejército soldado militar arma pistola fusil bala bomba batalla combate luchar ataque atacar victoria derrota revolución protesta manifestación huelga frontera internacional exterior interior diplomacia embajada embajador cónsul consulado tratado acuerdo alianza',
 'Религия и традиции': 'religión religioso iglesia templo catedral capilla mezquita sinagoga monasterio convento sacerdote cura monje monja obispo arzobispo papa pastor rabino imán dios diosa divinidad santo santa sagrado divino ángel demonio diablo espíritu alma fe creer creencia oración rezar orar misa culto rito ritual ceremonia bendición bendecir pecado pecar perdón perdonar cielo paraíso infierno purgatorio resurrección cruz crucifijo biblia evangelio corán católico cristiano protestante ortodoxo musulmán islámico judío budista hinduista ateo ateísmo bautismo comunión boda funeral entierro cementerio navidad pascua cuaresma ramadán tradición costumbre leyenda mito mitología superstición',
}
OVERRIDES = {word: topic for topic, text in TOPIC_WORDS.items() for word in text.split()}
OVERRIDES.update({'familia':'Семья и люди','ratón':'Животные','naranja':'Еда','rosa':'Растения и сад','tableta':'Тело и здоровье','pastel':'Еда','imán':'Наука и материалы','carta':'Общение и отношения','impresión':'Общие понятия','dureza':'Описание и свойства','interés':'Общие понятия','calor':'Погода и климат','comprobar':'Действия и события'})
# Editorial corrections of misleading or overly narrow primary glosses.
GLOSS_OVERRIDES = {'pastel':'пирожное; торт', 'comprobar':'проверять; подтверждать', 'dureza':'твёрдость; жёсткость', 'que':'что; который', 'me':'меня; мне', 'nuestro':'наш', 'ese':'этот; тот', 'ya':'уже', 'señor':'господин; сеньор', 'lo':'его; это'}
# Category names come from Russian Wiktionary; structural/editorial categories are ignored.
CATEGORY_RULES = [
 ('Тело и здоровье', 'болезн|медицин|анатом|врач|лечен|патолог|хирург|лекарств|фоби|гормон|кровь|мускул|горло|голов|глаз|тел[ао]|части тела|зуб|кост|нерв|здоров'),
 ('Животные', 'животн|зоолог|насеком|собак|кош|птиц|рыб|пресмык|земновод|млекоп|грызун|моллюск|пауко|черв|скот|лошад|хищн|паразит'),
 ('Растения и сад', 'растен|ботан|цвет[ыо]|дерев|кустар|плод|гриб|водорос|соснов|злак|сложноцвет|лист|трав[ыа]'),
 ('Еда', 'пищ|ед[аы]|напит|кулинар|фрукт|овощ|выпеч|хлеб|приправ|специ[ия]|мяс|сладост|посуда|суп[ыа]|макарон|круп|молоч|сыра'),
 ('Работа и профессии', 'професси|должност|работник|ремесл|производств|предприним|экономические роли|заняти[яе] людей'),
 ('Семья и люди', 'родств|семь|родител|социальные роли|мужчин|женщин|дет[иес]|возраст|национальная принадлеж'),
 ('Одежда и внешность', 'одежд|обув|головные убор|украшен|космет|причёс|причес|волос|швей|ткани|красот'),
 ('Дом и быт', 'мебел|быт|уборк|домашн|помещен|сосуд|ванн|постел|сантех|осветитель|жилищ'),
 ('В городе', 'здани|сооружен|населённ|населенн|города|городск|архитектур|улиц|магазин|площад|поселен'),
 ('Транспорт и путешествия', 'транспорт|автомоб|корабл|суд[ао]|авиац|самолёт|самолет|путешеств|туризм|железнодор|двигател|дорог|плавани'),
 ('Покупки и деньги', 'ден[ье]г|деньги|торговл|финанс|налог|банков|валют|покуп|экономик|стоимост|платёж|платеж'),
 ('Учёба и языки', 'учеб|учёб|образован|письмен|языкознан|лингв|граммат|части речи|знаки препин|перевод|алфавит|фонет|орфограф|студент'),
 ('Культура и искусство', 'музык|литератур|теат|кино|искусств|живопис|скульп|танц|художеств|поэз|культур|творчеств|жанр|рисован|фотограф'),
 ('Спорт и игры', 'спорт|игр[аы]|футбол|теннис|плаван|лыж|шахмат|гимнаст|охот|рыболов'),
 ('Технологии и связь', 'компьютер|информат|программ|электрон|вычислит|телефон|интернет|связ[ьи]|сеть|электротех|машин|механизм|прибор|инструмент|приспособл|технолог'),
 ('Погода и климат', 'погод|метеор|климат|осадк|атмосфер|вет[ерр]|облак|мороз'),
 ('Природа и география', 'географ|природ|ландшафт|водоём|водоем|рек[иа]|озёр|озер|мор[яе]|гор[ыа]|остров|континент|небесн|косм|океан|вулкан|рельеф|лес[ао]|светила'),
 ('Время и календарь', 'врем[яе]|месяц|дни недели|времена года|суток|календар|длитель|даты|век[аи]'),
 ('Числа и измерения', 'числ|количест|измерен|величин|единиц|номер|расстояни|размер|дол[ия]|вес[аы]'),
 ('Цвета и формы', 'цвет|форм[аы]|геометр|многоугол|многогран|лини[ия]|крив[ыая]|фигур[аы]|угол|объём|объем'),
 ('Эмоции и характер', 'эмоц|чувств|характер|страх|храбр|оценк|психол|радост|счаст|печал|желан|удовольств|темперамент'),
 ('Общение и отношения', 'общен|реч[ьи]|речев|приветств|межличност|отношен|звучан|голос|словес|дружб|обман|конфликт'),
 ('Общество и закон', 'закон|юрид|право|полит|государств|преступ|военн|оруж|войн|арм[ия]|социальн|обществен|титул|организац|управлен|судеб|полици'),
 ('Религия и традиции', 'религи|бог[иа]|христиан|церков|духов|ритуал|мифолог|праздник|похорон|священ'),
 ('Наука и материалы', 'наук|физик|хими|биолог|материал|веществ|металл|минерал|соли|частиц|магнет|электрич|полимер|цитолог|углеводород|горные породы|драгоцен|научн'),
 ('Движение и положение', 'движен|направлен|мест[оа]|положен|пространств|перемещ'),
]
POS_LABELS = {'noun':'существительное','verb':'глагол','adj':'прилагательное','adv':'наречие','prep':'предлог','pron':'местоимение','num':'числительное','conj':'союз','intj':'междометие','article':'артикль','particle':'частица'}
EXCLUDED_TAGS = {'form-of','obsolete','archaic','vulgar','offensive','derogatory','no-gloss'}
BAD_GLOSS = re.compile('форма (?:глагола|множественного|единственного)|уменьш.-ласк.|бран[.]|вульг[.]|устар[.]|неценз[.]|груб[.]|отсутствует|значение неизвестно|падеж|причастие (?:от|глагола)',re.I)


def clean(text):
    text = unicodedata.normalize('NFC',text).strip()
    text = re.sub(r'\s+',' ',text)
    # Some extracted entries have dangling template punctuation or grammar notes.
    if text.count('(') != text.count(')'):
        text = text.split('(')[0].strip()
    text = re.split(r' К некоторым | Смотри | См[.] также | Примеры:',text)[0]
    return text.rstrip(' (;,')


def topic(entry, sense):
    if entry['word'] in OVERRIDES:
        return OVERRIDES[entry['word']]
    names = [c['name'].removesuffix('/es').lower() for c in entry.get('categories',[]) + sense.get('categories',[]) if isinstance(c,dict) and c['name'].endswith('/es')]
    names = [n for n in names if not n.startswith(('слова ', 'статьи ', 'нет ', 'требуется ', 'омонимы','мужской род','женский род','общий род','словоформы'))]
    for name,pattern in CATEGORY_RULES:
        if any(re.search(r'\b(?:'+pattern+')',n) for n in names):
            return name
    return {'verb':'Действия и события','adj':'Описание и свойства','adv':'Наречия и связки','prep':'Местоимения и служебные слова','pron':'Местоимения и служебные слова','conj':'Местоимения и служебные слова','article':'Местоимения и служебные слова','particle':'Местоимения и служебные слова','intj':'Общение и отношения','num':'Числа и измерения'}.get(entry['pos'],'Общие понятия')


def priority(entry):
    word,pos=entry['word'],entry['pos']
    if word in {'si','que','cuando','como','donde','mientras','aunque','porque'}:return 0 if pos=='conj' else 5
    if word in {'este','ese','aquel','esta','esa','aquella','todo','nada','algo','otro','cada','mucho','poco'}:return 0 if pos=='pron' else 3
    if word in {'bien','mal','ya','solo','aún','aun','luego','tarde','temprano'}:return 0 if pos=='adv' else 3
    if word.endswith(('ar','er','ir')) and pos=='verb':return 0
    return {'noun':1,'verb':2,'adj':3,'adv':4,'pron':2,'conj':2,'prep':2}.get(pos,3)


def build(dictionary, frequency):
    frequency = Path(frequency)
    rank = {line.split()[0]:n+1 for n,line in enumerate(frequency.read_text().splitlines())}
    candidates = collections.defaultdict(list)
    for line in Path(dictionary).open():
        entry = json.loads(line)
        word = entry['word']
        if not re.fullmatch('[a-záéíóúüñ]+',word) or word not in rank or entry['pos'] not in POS_LABELS:
            continue
        if entry['pos'] == 'verb' and not re.search(r'(?:ar|er|ir|ír)(?:se)?$', word):
            continue
        for sense in entry.get('senses',[]):
            if not sense.get('glosses') or sense.get('form_of') or set(sense.get('tags',[])) & EXCLUDED_TAGS:
                continue
            gloss = clean('; '.join(sense['glosses']))
            if not re.search('[а-яё]',gloss) or not 1<=len(gloss)<=160 or BAD_GLOSS.search(gloss):
                continue
            candidates[word].append((entry,sense,gloss))
            break
    # Keep authored starter cards byte-for-byte, including stable progress IDs.
    spec=importlib.util.spec_from_file_location('starter',ROOT/'starter_words.py')
    starter=importlib.util.module_from_spec(spec);spec.loader.exec_module(starter)
    words=list(starter.WORDS)
    seen={w['spanish'] for w in words}
    for word in sorted(candidates,key=lambda word:rank[word]):
        if word in seen:
            continue
        entry,sense,gloss=min(candidates[word],key=lambda item:priority(item[0]))
        gloss = GLOSS_OVERRIDES.get(word,gloss)
        words.append(dict(id='es-'+hashlib.sha256(word.encode()).hexdigest()[:16],spanish=word,russian=gloss,example='',category=topic(entry,sense),part_of_speech=POS_LABELS[entry['pos']],source='https://ru.wiktionary.org/wiki/'+quote(word,safe=''),frequency_rank=rank[word]))
        seen.add(word)
        if len(words)==5000:
            break
    assert len(words)==5000 and len(seen)==5000
    (ROOT/'data'/'words.json').write_text(json.dumps(words,ensure_ascii=False,indent=2)+'\n')
    metadata={'count':len(words),'topics':dict(collections.Counter(w['category'] for w in words)),'dictionary_sha256':hashlib.sha256(Path(dictionary).read_bytes()).hexdigest(),'frequency_sha256':hashlib.sha256(frequency.read_bytes()).hexdigest(),'sources':['https://kaikki.org/ruwiktionary/Испанский/','https://github.com/hermitdave/FrequencyWords'],'data_license':'CC-BY-SA-4.0','selection':'Distinct lowercase Spanish headwords with Russian glosses, ordered by subtitle frequency; starter IDs retained. Automated topic mapping; not a CEFR level list.'}
    (ROOT/'data'/'manifest.json').write_text(json.dumps(metadata,ensure_ascii=False,indent=2)+'\n')
    print(json.dumps(metadata,ensure_ascii=False,indent=2))


if __name__=='__main__':
    build(*sys.argv[1:])
