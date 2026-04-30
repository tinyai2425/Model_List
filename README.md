## Model List说明

### 1. 输入json文件参数（/model_json_in）
`model_name`：与Hugging Face模型名称相同。

`model_type`：模型类型，例如：text, embed, rerank, vlm。

`family, families`：与Hugging Face模型配置文件config.json中`model_type`保持一致。

`task`：选自Hugging Face模型原始标签：挑出关键、能反映出模型特性的。修改：空格改为_，字母均为小写，关键特性放前面。

`function`：标识模型是否具有深度思考的能力，能则标为thinking，否则/。

`license`：来自于Hugging Face模型License标签的内容。

### 2. 运行说明

若新增/修改模型，则在./model_list/model_json_in中添加/修改模型文件基本信息。


得到单个模型的model list配置信息：
```
cd model_list/
python Gen_model_json.py ./model_json_in/DeepSeek-R1-Distill-Qwen-7B-list-in.json
```
While list的信息直接添加在 ./model_list/WhiteList_json 中。


生成最终的model list文件：
- 添加model：`python Gen_final_model_list.py md add ./model_json_out/DeepSeek-R1-Distill-Qwen-7B-list-20250728.json`
- 修改model：`python Gen_final_model_list.py md update ./model_json_out/DeepSeek-R1-Distill-Qwen-7B-list-20250728.json`
- 删除model：`python Gen_final_model_list.py md delete DeepSeek-R1-Distill-Qwen-7B`
- 添加white list：`python Gen_final_model_list.py wl add ./WhiteList_json/chatbox.json`
- 修改white list：`python Gen_final_model_list.py wl update ./WhiteList_json/chatbox.json`
- 删除white list：`python Gen_final_model_list.py wl delete com.haitai.htbrowser`
- 适配white list：`python Gen_final_model_list.py wl all ./WhiteList_json/modellist_wl.json`(含完整新白名单)