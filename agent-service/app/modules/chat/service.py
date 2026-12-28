from collections.abc import AsyncIterator

from fastapi.sse import ServerSentEvent
from langchain_core.messages import AIMessage, HumanMessage
from langgraph.graph.state import CompiledStateGraph
from langgraph.stream import CustomTransformer
from langgraph.types import Command
from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.schemas import AdditionalInfo
from app.modules.chat.schema import ChatRequest
from app.modules.chat_threads.exceptions import ChatThreadNotFoundError
from app.modules.chat_threads.repository import ChatThreadRepository


class ChatService:
    def __init__(self, session: AsyncSession, agent: CompiledStateGraph):
        self.repository = ChatThreadRepository(session)
        self.agent = agent

    async def chat_stream(
        self,
        user_id: int,
        request: ChatRequest,
    ) -> AsyncIterator[ServerSentEvent]:
        # 1.校验会话是否属于当前用户
        thread = await self.repository.find_owned(
            request.thread_id,
            user_id,
        )
        if thread is None:
            raise ChatThreadNotFoundError

        # 2.校验通过后，调用Agent

        # 2.1.准备Agent输入：可能是新消息，也可能是对上一次中断的确认结果
        if request.decision:
            _input = Command(resume=request.decision)
        else:
            _input = {"messages": [HumanMessage(content=request.message)]}
        config = {"configurable": {"thread_id": str(request.thread_id)}}

        # 2.2.使用v3协议获取异步事件流
        #    transformers=[CustomTransformer] 让子Graph的 custom 事件也能被读到
        #    context 把当前用户身份传给工具（工具通过 runtime.context.user_id 取）
        stream = await self.agent.astream_events(
            _input,
            config,
            version="v3",
            transformers=[CustomTransformer],
            context={"user_id": user_id},
        )

        # 2.3.记录最终AI消息id和引用信息
        final_message_id: str | None = None
        additional_info: AdditionalInfo = {}

        async for event in stream: #事件流包含某个节点运行完成、状态发生变化、工具开始执行各种事件
            '''
        每个事件对象的结构大致如下：
        {
            "type": "event",
            "method": "messages",     # ← 事件类型
            "params": {...},          # ← 具体数据
            "seq": 123
        }
            '''
            method = event["method"]

            # 2.3.1.消息事件：把文本增量推给前端
            if method == "messages":
                data = event["params"]["data"][0]
                if isinstance(data, AIMessage):
                    yield ServerSentEvent(data=data.text, event="message")
                elif data.get("delta") and data["delta"].get("text"):
                    yield ServerSentEvent(
                        data=data["delta"]["text"], event="message"
                    )
                elif data.get("event") == "message-start" and data.get("id"):
                    # 第一个消息片段会传递 Message 的 id
                    final_message_id = data["id"]

            # 2.3.2.自定义事件：条款引用信息
            elif method == "custom":
                data = event["params"]["data"]
                if isinstance(data, dict) and data.get("type") == "additional_info":
                    additional_info = data.get("data", {})
                    yield ServerSentEvent(
                        data=additional_info, event="additional_info"
                    )

        # 2.4.有中断时，把中断信息发给前端（等待用户确认）
        interrupts = await stream.interrupts()
        for item in interrupts:
            yield ServerSentEvent(data=item.value, event="interrupt")

        # 2.5.把引用信息写回State，刷新页面后还能展示
        if final_message_id and additional_info:
            await self.agent.aupdate_state(
                config,
                {"additional_info": {final_message_id: additional_info}},
            )

        # 2.6.返回结束标识
        yield ServerSentEvent(data="[DONE]", event="done")
