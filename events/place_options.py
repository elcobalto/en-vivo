"""The regions and cities people pick from when they say where they live (sign-up and profile settings).

A country listed here gets a region list, and each region a city list (with "Other city" for the rest); any other
country keeps the free-text boxes. Names are the standard ones ``places`` uses (Santiago stands for all of Greater
Santiago, its communes included), and cities added to the ``City`` table in the admin are offered too.
"""
from __future__ import annotations

# Chile's regions from north to south, each with its main cities.
CHILE = {
    "Arica y Parinacota": ["Arica", "Putre"],
    "Tarapacá": ["Iquique", "Alto Hospicio", "Pozo Almonte", "Pica"],
    "Antofagasta": ["Antofagasta", "Calama", "Tocopilla", "Mejillones", "Taltal", "San Pedro de Atacama"],
    "Atacama": ["Copiapó", "Vallenar", "Caldera", "Chañaral", "Diego de Almagro", "Huasco", "Tierra Amarilla"],
    "Coquimbo": ["La Serena", "Coquimbo", "Ovalle", "Illapel", "Vicuña", "Los Vilos", "Salamanca", "Andacollo",
                 "Monte Patria", "Combarbalá"],
    "Valparaíso": ["Valparaíso", "Viña del Mar", "Concón", "Quilpué", "Villa Alemana", "Limache", "Olmué", "Quillota",
                   "La Calera", "San Antonio", "Cartagena", "Algarrobo", "El Quisco", "Casablanca", "Quintero",
                   "Puchuncaví", "La Ligua", "Los Andes", "San Felipe", "Llay-Llay", "Isla de Pascua"],
    "Región Metropolitana": ["Santiago", "Colina", "Lampa", "Tiltil", "Buin", "Paine", "Pirque", "San José de Maipo",
                             "Calera de Tango", "Talagante", "Peñaflor", "Padre Hurtado", "El Monte", "Isla de Maipo",
                             "Melipilla", "Curacaví", "María Pinto", "Alhué", "San Pedro"],
    "O'Higgins": ["Rancagua", "Machalí", "Graneros", "Rengo", "San Vicente de Tagua Tagua", "San Fernando",
                  "Chimbarongo", "Santa Cruz", "Pichilemu"],
    "Maule": ["Talca", "Curicó", "Linares", "Constitución", "Cauquenes", "Molina", "Parral", "San Javier", "Teno"],
    "Ñuble": ["Chillán", "Chillán Viejo", "San Carlos", "Bulnes", "Quirihue", "Yungay", "Coihueco"],
    "Biobío": ["Concepción", "Talcahuano", "San Pedro de la Paz", "Hualpén", "Chiguayante", "Coronel", "Lota", "Tomé",
               "Penco", "Los Ángeles", "Nacimiento", "Mulchén", "Lebu", "Arauco", "Cañete", "Curanilahue"],
    "La Araucanía": ["Temuco", "Padre Las Casas", "Villarrica", "Pucón", "Angol", "Victoria", "Lautaro",
                     "Nueva Imperial", "Carahue", "Curacautín"],
    "Los Ríos": ["Valdivia", "La Unión", "Río Bueno", "Panguipulli", "Los Lagos", "Paillaco", "Lanco", "Futrono"],
    "Los Lagos": ["Puerto Montt", "Puerto Varas", "Osorno", "Frutillar", "Llanquihue", "Calbuco", "Castro", "Ancud",
                  "Quellón", "Chaitén"],
    "Aysén": ["Coyhaique", "Puerto Aysén", "Chile Chico", "Cochrane", "Puerto Cisnes"],
    "Magallanes": ["Punta Arenas", "Puerto Natales", "Porvenir", "Puerto Williams"],
}

PLACES = {"CL": CHILE}


def place_options() -> dict[str, dict[str, list[str]]]:
    """{country code: {region: [cities]}}, regions in their listed order, plus the admin's City table."""
    from .models import City

    options = {code: {region: list(cities) for region, cities in regions.items()} for code, regions in PLACES.items()}
    for city in City.objects.filter(country__in=list(options), region__isnull=False).select_related("region"):
        cities = options[city.country.code].setdefault(city.region.name, [])
        if city.name not in cities:
            cities.append(city.name)
    return options
