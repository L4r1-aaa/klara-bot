"""
Cog de exemplo para o bot Klara (discord.py 2.x).

Envia cada mensagem do canal de triagem para o webhook do n8n e executa
a ação devolvida (responder, alertar a moderação, apagar ou criar evento).

Só o usuário cujo ID está em DONO_DISCORD_ID pode pedir para criar eventos
na agenda. Para as demais pessoas, a API recusa o pedido com educação.

Adapte o carregamento ao jeito que o seu bot já carrega cogs, por exemplo:
    await bot.load_extension("bot.triagem")

Requer a intent de conteúdo de mensagens ativada no código e no Portal do Desenvolvedor.
"""
import os

import aiohttp
import discord
from discord.ext import commands


class Triagem(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self.url = os.getenv("N8N_WEBHOOK_URL")
        self.canal_id = int(os.getenv("TRIAGEM_CANAL_ID") or 0)
        self.dono_id = int(os.getenv("DONO_DISCORD_ID") or 0)

    @commands.Cog.listener()
    async def on_message(self, message: discord.Message):
        if message.author.bot or not self.url:
            return
        # Mensagens diretas (DM) sempre passam, para a agenda funcionar fora do canal.
        em_dm = message.guild is None
        if self.canal_id and not em_dm and message.channel.id != self.canal_id:
            return
        if not message.content.strip():
            return

        payload = {
            "mensagem": message.content,
            "autor": message.author.display_name,
            "pode_agendar": bool(self.dono_id) and message.author.id == self.dono_id,
        }
        try:
            async with aiohttp.ClientSession() as session:
                async with session.post(
                    self.url, json=payload, timeout=aiohttp.ClientTimeout(total=100)
                ) as resp:
                    if resp.status != 200:
                        return
                    dados = await resp.json()
        except Exception as e:
            print(f"[triagem] falha ao falar com o n8n: {e}")
            return

        acao = dados.get("acao")
        resposta = dados.get("resposta_klara", "")

        if acao == "apagar":
            try:
                await message.delete()
            except discord.Forbidden:
                print("[triagem] sem permissão para apagar mensagens.")
        elif acao == "alertar_moderacao":
            await message.add_reaction("⚠️")
            if resposta:
                await message.reply(resposta, mention_author=False)
        elif acao in ("responder", "criar_evento") and resposta:
            link = dados.get("link_evento")
            if acao == "criar_evento" and link:
                resposta = f"{resposta}\n{link}"
            await message.reply(resposta, mention_author=False)


async def setup(bot: commands.Bot):
    await bot.add_cog(Triagem(bot))
