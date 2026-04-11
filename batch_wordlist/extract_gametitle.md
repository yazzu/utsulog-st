## extract_gametitle_from_ndjson.py

環境変数:VIDEOS_NDJSON から title を抽出する
ゲームタイトルをgame_title.txt に保存する
- 【】で囲まれている
- ゲームタイトル自体は "#","＃"を含まない
- 03_exclude_keywords.txt に含まれる単語は除外する
- 03_replace_keywords.tsv に置換前\t置換後 の形式で書かれているものは置換する

### TEST CASE 1
【 #クロノトリガー 】#5「とけよ封印呼べよ嵐」から！嵐を呼ぶモーレツ！メイド一団の逆襲【クロノ・トリガー】
    -> クロノトリガー
