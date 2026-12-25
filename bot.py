import os, asyncio, sqlite3, shutil, re
import discord
from discord.ext import commands
from dotenv import load_dotenv
load_dotenv()
backend=os.getenv('BACKEND','incus')
if backend not in ('incus','lxc'): raise ValueError('Invalid backend')
owner=int(os.environ['OWNER_ID']); role=int(os.getenv('DEPLOY_ROLE_ID') or '0')
ram=int(os.getenv('DEFAULT_RAM','4')); cpu=int(os.getenv('DEFAULT_CPU','1')); disk=int(os.getenv('DEFAULT_DISK','30'))
if min(ram,cpu,disk)<1: raise ValueError('Resource limits must be positive')
intents=discord.Intents.default(); intents.message_content=True
bot=commands.Bot(command_prefix='$',intents=intents)
db=sqlite3.connect('evm.db'); db.execute('CREATE TABLE IF NOT EXISTS vps (user INTEGER PRIMARY KEY, name TEXT UNIQUE)'); db.commit()
db.execute('CREATE TABLE IF NOT EXISTS admins (user INTEGER PRIMARY KEY)'); db.commit()
def is_admin(uid):
 return uid==owner or db.execute('SELECT 1 FROM admins WHERE user=?',(uid,)).fetchone() is not None
lock=asyncio.Lock()
images={'ubuntu22':'images:ubuntu/22.04','ubuntu24':'images:ubuntu/24.04','debian12':'images:debian/12'}
async def run(*args):
 p=await asyncio.create_subprocess_exec(backend,*args,stdout=asyncio.subprocess.PIPE,stderr=asyncio.subprocess.PIPE)
 try: out,err=await asyncio.wait_for(p.communicate(),180)
 except asyncio.TimeoutError:
  p.kill(); await p.wait(); raise RuntimeError('Operation timed out; inspect host before retrying')
 if p.returncode: raise RuntimeError(err.decode()[:500])
 return out.decode()
def lookup(uid):
 row=db.execute('SELECT name FROM vps WHERE user=?',(uid,)).fetchone(); return row[0] if row else None
@bot.check
async def scope(ctx): return ctx.guild is not None
async def provision(ctx,user,osname):
 if osname not in images: return await ctx.send('Choose ubuntu22, ubuntu24 or debian12.')
 async with lock:
  if lookup(user.id): return await ctx.send('User already has a VPS.')
  if db.execute('SELECT COUNT(*) FROM vps').fetchone()[0]>=int(os.getenv('MAX_VPS','2')): return await ctx.send('Capacity limit reached.')
  name=f'evm-{user.id}'
  msg=await ctx.send('Creating isolated container…')
  await run('launch',images[osname],name,'-c',f'limits.memory={ram}GiB','-c',f'limits.cpu={cpu}','-c','security.privileged=false','-c','security.nesting=false','-d',f'root,size={disk}GiB')
  db.execute('INSERT INTO vps VALUES (?,?)',(user.id,name)); db.commit()
  await msg.edit(content='VPS created. Use $manage.')
def can_deploy(member):
 return is_admin(member.id) or (role != 0 and any(r.id==role for r in member.roles))
class OSSelect(discord.ui.View):
 def __init__(self,ctx,target,admin=False):
  super().__init__(timeout=60); self.ctx=ctx; self.target=target; self.admin=admin; self.used=False
 @discord.ui.select(placeholder='Choose operating system',options=[discord.SelectOption(label='Ubuntu 22.04 LTS',value='ubuntu22'),discord.SelectOption(label='Ubuntu 24.04 LTS',value='ubuntu24'),discord.SelectOption(label='Debian 12',value='debian12')])
 async def choose(self,i,select):
  if i.user.id!=self.ctx.author.id or self.used:
   return await i.response.send_message('This menu is not available to you.',ephemeral=True)
  if not (is_admin(i.user.id) if self.admin else can_deploy(i.user)):
   return await i.response.send_message('Permission denied.',ephemeral=True)
  self.used=True; self.stop()
  await i.response.edit_message(content='OS selected. Checking deployment capacity.',view=None)
  try: await provision(self.ctx,self.target,select.values[0])
  except Exception: await self.ctx.send('Deployment failed. Ask the host administrator to inspect the backend.')
@bot.command()
async def deploy(ctx):
 if not can_deploy(ctx.author): return await ctx.send('Deployment requires the approved role.')
 await ctx.send('Select your VPS operating system:',view=OSSelect(ctx,ctx.author))
@bot.command()
async def create(ctx,user:discord.Member):
 if not is_admin(ctx.author.id): return await ctx.send('Permission denied.')
 await ctx.send('Select operating system:',view=OSSelect(ctx,user,True))
@bot.command(name='admin')
async def grant_admin(ctx,user:discord.Member):
 if ctx.author.id!=owner: return await ctx.send('Owner only.')
 if user.bot or user.id==owner: return await ctx.send('Choose a regular member.')
 db.execute('INSERT OR IGNORE INTO admins VALUES (?)',(user.id,)); db.commit()
 await ctx.send('Bot admin granted.')
@bot.command(name='admin-remove')
async def revoke_admin(ctx,user:discord.Member):
 if ctx.author.id!=owner: return await ctx.send('Owner only.')
 db.execute('DELETE FROM admins WHERE user=?',(user.id,)); db.commit()
 await ctx.send('Bot admin removed.')
@bot.command(name='admin-list')
async def admin_list(ctx):
 if not is_admin(ctx.author.id): return await ctx.send('Permission denied.')
 await ctx.send('Owner: '+str(owner)+'\nAdmins: '+', '.join(str(r[0]) for r in db.execute('SELECT user FROM admins'))[:1700])
class Manage(discord.ui.View):
 def __init__(self,uid,name): super().__init__(timeout=120); self.uid=uid; self.name=name
 async def interaction_check(self,i):
  if i.user.id==self.uid and lookup(self.uid)==self.name: return True
  await i.response.send_message('Not your VPS.',ephemeral=True); return False
 async def action(self,i,action):
  await i.response.defer(ephemeral=True)
  try:
   async with lock:
    if lookup(self.uid)!=self.name: raise RuntimeError('VPS no longer assigned')
    result=await run(action,self.name)
   await i.followup.send((result[:1500] if action=='info' else 'Completed.'),ephemeral=True)
  except Exception: await i.followup.send('Operation failed. Contact admin.',ephemeral=True)
 @discord.ui.button(label='Start',style=discord.ButtonStyle.green)
 async def start(self,i,b): await self.action(i,'start')
 @discord.ui.button(label='Stop',style=discord.ButtonStyle.red)
 async def stop(self,i,b): await self.action(i,'stop')
 @discord.ui.button(label='Restart')
 async def restart(self,i,b): await self.action(i,'restart')
 @discord.ui.button(label='Stats')
 async def stats(self,i,b): await self.action(i,'info')
@bot.command()
async def manage(ctx):
 name=lookup(ctx.author.id)
 if not name: return await ctx.send('No VPS assigned.')
 await ctx.send(embed=discord.Embed(title='EVM V4 | VPS Manager',description=name),view=Manage(ctx.author.id,name))
@bot.command()
async def delete(ctx,user:discord.Member,confirm=''):
 if not is_admin(ctx.author.id) or confirm!='CONFIRM': return
 async with lock:
  name=lookup(user.id)
  if not name: return await ctx.send('No VPS.')
  await run('delete',name,'--force'); db.execute('DELETE FROM vps WHERE user=?',(user.id,)); db.commit()
 await ctx.send('Deleted.')
@bot.command()
async def vpslist(ctx):
 if is_admin(ctx.author.id): await ctx.send(str(db.execute('SELECT * FROM vps').fetchall())[:1800])
@bot.event
async def on_command_error(ctx,error):
 if isinstance(error,commands.CheckFailure): return
 await ctx.send('Command failed. Check configuration or contact admin.')
bot.run(os.environ['DISCORD_TOKEN'])
