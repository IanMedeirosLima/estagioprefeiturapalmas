import json
import requests
import redis
from fastapi import FastAPI, Request, HTTPException, Depends
from fastapi.security import APIKeyHeader
from slowapi import Limiter, _rate_limit_exceeded_handler
from slowapi.util import get_remote_address
from slowapi.errors import RateLimitExceeded

limiter = Limiter(key_func=get_remote_address)
app = FastAPI(title="PokéAPI Proxy CRM-TO")
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

cache = redis.Redis(host='localhost', port=6379, db=0, decode_responses=True)

API_KEY_NAME = "X-Auth-Token"
api_key_header = APIKeyHeader(name=API_KEY_NAME, auto_error=False)

def verificar_permissao(api_key: str = Depends(api_key_header)):

    CHAVE_VALIDA = "crm_estagio_2024"
    if api_key != CHAVE_VALIDA:
        raise HTTPException(
            status_code=403, 
            detail="Acesso negado: Token inválido ou ausente"
        )
    return api_key

@app.get("/")
def home():
    return {"message": "API de Pokemons ativa! Use /pokemon/{nome}"}

@app.get("/pokemon/{name}")
@limiter.limit("10/minute")
async def get_pokemon(request: Request, name: str, token: str = Depends(verificar_permissao)):
    """
    Consulta informações de um Pokemon com Cache e Rate Limit.
    """
    pokemon_name = name.lower().strip()
    
    try:
        cached_pokemon = cache.get(pokemon_name)
        if cached_pokemon:
            print(f"DEBUG: {pokemon_name} encontrado no cache!")
            return json.loads(cached_pokemon)
    except redis.ConnectionError:
        print("AVISO: Redis está offline, buscando direto na API.")

    print(f"DEBUG: Buscando {pokemon_name} na PokéAPI externa...")
    url = f"https://pokeapi.co/api/v2/pokemon/{pokemon_name}"
    response = requests.get(url)

    if response.status_code == 404:
        raise HTTPException(status_code=404, detail="Pokemon não encontrado na base da PokéAPI")
    
    if response.status_code != 200:
        raise HTTPException(status_code=response.status_code, detail="Erro ao consultar PokéAPI")

    dados_pokemon = response.json()

    try:
        cache.setex(pokemon_name, 3600, json.dumps(dados_pokemon))
    except redis.ConnectionError:
        pass

    return dados_pokemon