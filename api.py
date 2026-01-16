import os
import pymysql
import pandas as pd
import google.generativeai as genai
from dotenv import load_dotenv

# 1. 환경 변수 로드 (API 키, DB 정보 가져오기)
load_dotenv()

GENAI_API_KEY = os.getenv("GOOGLE_API_KEY")
genai.configure(api_key=GENAI_API_KEY)

# 2. DB 연결 함수 
def get_data_from_db(sql_query):
    try:
        # DB 접속 시도
        conn = pymysql.connect(
            host=os.getenv("DB_HOST"),
            user=os.getenv("DB_USER"),
            password=os.getenv("DB_PASSWORD"),
            db=os.getenv("DB_NAME"),
            port=int(os.getenv("DB_PORT")),
            charset='utf8mb4',
            cursorclass=pymysql.cursors.DictCursor
        )
        
        # 쿼리 실행
        df = pd.read_sql(sql_query, conn)
        conn.close()
        return df
        
    except Exception as e:
        return f"DB Error: {e}"

# 3. AI 설정 
def ask_gemini(user_question):
    # DB 구조를 설명해주는 부분 (DDL)
    # 실제 운영하시는 테이블 구조에 맞춰서 수정이 필요할 수 있습니다.
    schema_info = """
    [Table Schema]
    1. Product2 (Table)
       - ProductCode (PK): 제품 코드
       - Name: 제품명
       - Product_Group__c: 제품군 (VSAT, TVRO 등)
    
    2. Serial (Table)
       - Name: 시리얼 번호
       - Product_Code__c (FK): Product2와 연결되는 코드
       - Account_2__c: 고객사 이름
       - Sales_Date_2__c: 판매일자
       - Labor_Warranty_Expired_Date__c: 보증 만료일
       
    3. Case (Table)
       - CaseNumber: 접수 번호
       - Serial_number__c (FK): Serial 테이블의 Name과 연결
       - Subject: 이슈 제목
       - Priority: 중요도 (Critical, Regular)
    """

    # 시스템 프롬프트
    system_prompt = f"""
    당신은 10년 차 데이터 분석가이자 SQL 전문가입니다.
    사용자의 질문을 듣고 실행 가능한 MySQL 쿼리를 작성하세요.
    
    [Rules]
    1. 오직 SQL 쿼리문만 출력하세요. (설명 X, 마크다운 ```sql ... ``` 제거)
    2. 아래 제공된 스키마(Schema)를 엄격히 준수하세요.
    3. 날짜 계산 시 NOW() 혹은 CURDATE() 함수를 사용하세요.
    
    {schema_info}
    """

    # 모델 생성
    model = genai.GenerativeModel(
        model_name='gemini-1.5-flash', # 혹은 pro
        system_instruction=system_prompt
    )

    # 1단계: 질문 -> SQL 변환
    response = model.generate_content(user_question)
    generated_sql = response.text.replace("```sql", "").replace("```", "").strip()
    
    print(f"\n[AI가 생성한 SQL]\n{generated_sql}\n")
    
    return generated_sql

# 4. 메인 실행 로직
if __name__ == "__main__":
    print("🤖 AI 데이터 분석가 가동 (종료하려면 'q' 입력)")
    
    while True:
        user_input = input("\n질문을 입력하세요: ")
        if user_input.lower() == 'q':
            break
            
        # 1. AI가 쿼리 작성
        sql = ask_gemini(user_input)
        
        # 2. DB에서 데이터 조회 (SQL 실행)
        if sql.startswith("SELECT"):
            result_df = get_data_from_db(sql)
            
            # 3. 결과 출력
            if isinstance(result_df, pd.DataFrame) and not result_df.empty:
                print(f"[조회 결과 - 총 {len(result_df)}건]")
                print(result_df.head(10)) # 상위 10개만 출력
                print("..." if len(result_df) > 10 else "")
                
                # (옵션) 여기서 결과를 다시 Gemini에게 던져서 요약해달라고 할 수도 있음
            else:
                print("결과가 없거나 에러가 발생했습니다.")
                print(result_df)
        else:
            print("SQL 생성에 실패했습니다.")