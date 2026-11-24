"""智汇笔记知识 Agent：独立于 Flask 的检索与问答内核。

对外只暴露 Agent / AgentConfig；本包不 import Flask、不写主数据库，
索引存放在自己的 SQLite 文件里，可单独运行，也可被后端内嵌调用。
"""
from agent.core import Agent, AgentConfig

__all__ = ["Agent", "AgentConfig"]
__version__ = "0.1.0"
